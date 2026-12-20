-- DoseCerta · 14 · Recusas de dose, frequência cardíaca e peso
-- Rode DEPOIS dos arquivos 01 a 13. Pode rodar de novo sem perder dados.
-- Atenção: se um dia rodar de novo o 05, o 09 ou o 13, rode este arquivo logo depois.
--
-- Recusa = a pessoa avisou que NÃO vai tomar aquela dose (com o motivo). O robô para de lembrar
-- dela, ela não conta como esquecida e aparece no relatório em "Ocorrências".
-- Sinais vitais ganham frequência cardíaca (bpm) e peso. O peso é guardado em décimos de kg
-- (72,5 kg = 725) para usar a mesma coluna inteira das outras medidas.

create table if not exists public.doses_recusadas (
  id              uuid primary key default gen_random_uuid(),
  usuario_id      uuid not null references public.usuarios (id) on delete cascade,
  medicamento_id  uuid not null references public.medicamentos (id) on delete cascade,
  data            date not null,
  horario         text not null check (horario ~ '^[0-2][0-9]:[0-5][0-9]$'),
  motivo          text not null check (length(trim(motivo)) between 1 and 60),
  observacao      text not null default '' check (length(observacao) <= 300),
  registrado_em   timestamptz not null default now(),
  registrado_por  uuid references public.usuarios (id) on delete set null,
  registrado_via  text check (registrado_via in ('app', 'telegram')),
  unique (medicamento_id, data, horario)
);
create index if not exists doses_recusadas_usuario_idx on public.doses_recusadas (usuario_id, data);
alter table public.doses_recusadas enable row level security;
revoke all on public.doses_recusadas from anon, authenticated;

-- Sinais vitais: novos tipos
do $$
declare c record;
begin
  for c in select conname from pg_constraint
            where conrelid = 'public.sinais_vitais'::regclass and contype = 'c'
              and pg_get_constraintdef(oid) like '%tipo%'
  loop
    execute format('alter table public.sinais_vitais drop constraint %I', c.conname);
  end loop;
end $$;
alter table public.sinais_vitais add constraint sinais_vitais_tipos_check
  check (tipo in ('pressao', 'glicemia', 'frequencia', 'peso'));
alter table public.sinais_vitais add constraint sinais_vitais_valores_check
  check ((tipo = 'pressao') = (valor2 is not null));

-- Marcar dose (mesmo do arquivo 13): agora também apaga a recusa da mesma dose
create or replace function public.marcar_dose(
  p_usuario uuid, p_medicamento uuid, p_data date, p_horario text,
  p_tomado_em timestamptz default now(), p_por uuid default null
) returns void
language plpgsql
set search_path = public
as $$
begin
  if not exists (select 1 from medicamentos where id = p_medicamento and usuario_id = p_usuario) then
    return;
  end if;

  insert into doses_tomadas (usuario_id, medicamento_id, data, horario, tomado_em, registrado_por, registrado_via)
  values (p_usuario, p_medicamento, p_data, p_horario, coalesce(p_tomado_em, now()),
          coalesce(p_por, p_usuario), case when p_por is null then 'telegram' else 'app' end)
  on conflict (medicamento_id, data, horario) do nothing;

  if found then
    -- marcou como tomada: some a recusa que houver para a mesma dose
    delete from doses_recusadas where medicamento_id = p_medicamento and data = p_data and horario = p_horario;
    update medicamentos
       set estoque = greatest(estoque - qtd_por_dose, 0)
     where id = p_medicamento;
  end if;
end;
$$;

-- Robô: mesmo do arquivo 05, agora sem lembrar doses recusadas
create or replace function public.telegram_tick()
returns void
language plpgsql
set search_path = public
as $$
declare
  v_fuso   text := coalesce((select valor from configuracoes where chave = 'fuso'), 'America/Sao_Paulo');
  v_agora  timestamp;
  v_hoje   date;
  v_min    int;
  v_est    telegram_estado%rowtype;
  v_resp   record;
  v_upd    jsonb;
  r        record;
  v_atraso int;
  v_dose   text;
  v_quem   text;
begin
  if not exists (select 1 from configuracoes where chave = 'telegram_token') then
    return;
  end if;
  if not pg_try_advisory_xact_lock(55050) then   -- outra execução ainda está rodando
    return;
  end if;
  v_agora := now() at time zone v_fuso;
  v_hoje  := v_agora::date;
  v_min   := extract(hour from v_agora)::int * 60 + extract(minute from v_agora)::int;

  -- 1. O que chegou no robô
  select * into v_est from telegram_estado where id = 1;
  if v_est.pedido_id is not null then
    select status_code, content into v_resp from net._http_response where id = v_est.pedido_id;
    if found then
      if v_resp.status_code = 200 then
        for v_upd in select * from jsonb_array_elements(coalesce(v_resp.content::jsonb -> 'result', '[]'::jsonb)) loop
          begin
            perform telegram_processar(v_upd);
          exception when others then
            raise warning 'DoseCerta: mensagem do Telegram ignorada (%): %', sqlerrm, v_upd;
          end;
          v_est.ultimo_update := greatest(v_est.ultimo_update, (v_upd ->> 'update_id')::bigint);
        end loop;
      end if;
      v_est.pedido_id := null;
    elsif v_est.pedido_em < now() - interval '2 minutes' then
      v_est.pedido_id := null;   -- pedido perdido: pede de novo
    end if;
  end if;
  if v_est.pedido_id is null then
    v_est.pedido_id := tg_chamar('getUpdates', jsonb_build_object(
      'offset', v_est.ultimo_update + 1, 'timeout', 0,
      'allowed_updates', jsonb_build_array('message', 'callback_query')));
    v_est.pedido_em := now();
  end if;
  update telegram_estado
     set ultimo_update = v_est.ultimo_update, pedido_id = v_est.pedido_id, pedido_em = v_est.pedido_em
   where id = 1;

  -- 2. Lembretes das doses de hoje ainda não tomadas
  for r in
    select p.usuario_id, p.nome as paciente, p.telegram_chat_id, p.lembrete_telegram,
           p.cuidador_telegram_chat_id, p.alerta_cuidador,
           m.id as med_id, m.nome, m.dose, m.unidade, m.qtd_por_dose, m.instrucao, h.horario,
           split_part(h.horario, ':', 1)::int * 60 + split_part(h.horario, ':', 2)::int as hmin
      from perfis p
      join medicamentos m on m.usuario_id = p.usuario_id and m.ativo and m.desde <= v_hoje
                         and (m.ate is null or m.ate >= v_hoje)
      cross join lateral unnest(m.horarios) as h(horario)
     where ((p.telegram_chat_id is not null and p.lembrete_telegram)
            or (p.cuidador_telegram_chat_id is not null and p.alerta_cuidador))
       and not exists (select 1 from doses_tomadas d
                        where d.medicamento_id = m.id and d.data = v_hoje and d.horario = h.horario)
       and not exists (select 1 from doses_recusadas x
                        where x.medicamento_id = m.id and x.data = v_hoje and x.horario = h.horario)
  loop
    v_atraso := v_min - r.hmin;
    continue when v_atraso < 0 or v_atraso > 90;
    v_dose := trim(r.nome || ' ' || r.dose) || ' — ' || tg_qtd(r.qtd_por_dose, r.unidade);

    -- (os "if" ficam um dentro do outro: o envio só é anotado quando é mesmo a hora dele)
    if r.telegram_chat_id is not null and r.lembrete_telegram then
      if v_atraso <= 15 then
        if tg_registrar(r.usuario_id, r.med_id, v_hoje, r.horario, 'lembrete') then
          perform tg_enviar(r.telegram_chat_id,
            '💊 Hora do remédio (' || r.horario || ')' || chr(10) || v_dose ||
            coalesce(chr(10) || nullif(r.instrucao, ''), ''),
            jsonb_build_array(jsonb_build_array(jsonb_build_object(
              'text', '✅ Tomei', 'callback_data', 't|' || r.med_id || '|' || v_hoje || '|' || r.horario))));
        end if;
      elsif v_atraso between 30 and 45 then
        if tg_registrar(r.usuario_id, r.med_id, v_hoje, r.horario, 'repeticao') then
          perform tg_enviar(r.telegram_chat_id,
            '⏰ Lembrete: você ainda não marcou o remédio das ' || r.horario || chr(10) || v_dose,
            jsonb_build_array(jsonb_build_array(jsonb_build_object(
              'text', '✅ Tomei', 'callback_data', 't|' || r.med_id || '|' || v_hoje || '|' || r.horario))));
        end if;
      end if;
    end if;

    if r.cuidador_telegram_chat_id is not null and r.alerta_cuidador and v_atraso >= 60 then
      if tg_registrar(r.usuario_id, r.med_id, v_hoje, r.horario, 'cuidador') then
        v_quem := coalesce(nullif(r.paciente, ''), 'O paciente');
        perform tg_enviar(r.cuidador_telegram_chat_id,
          '⚠️ ' || v_quem || ' ainda não marcou o remédio das ' || r.horario || ' (mais de 1 hora de atraso).' ||
          chr(10) || v_dose);
      end if;
    end if;
  end loop;

  -- 3. Remédio acabando (uma vez por dia, a partir das 9h)
  if v_min >= 9 * 60 then
    for r in
      select p.usuario_id, p.telegram_chat_id, p.cuidador_telegram_chat_id, p.nome as paciente,
             m.id as med_id, m.nome, m.dose, m.unidade, m.estoque,
             m.estoque / (m.qtd_por_dose * cardinality(m.horarios)) as dias
        from perfis p
        join medicamentos m on m.usuario_id = p.usuario_id and m.ativo
                           and (m.ate is null or m.ate >= v_hoje)
       where (p.telegram_chat_id is not null or p.cuidador_telegram_chat_id is not null)
         and m.estoque / (m.qtd_por_dose * cardinality(m.horarios)) <= 3
         -- tratamento com prazo: só avisa se a caixa não dá até o último dia
         and (m.ate is null or m.estoque < m.qtd_por_dose * cardinality(m.horarios) * (m.ate - v_hoje + 1))
    loop
      if tg_registrar(r.usuario_id, r.med_id, v_hoje, '', 'estoque') then
        v_dose := '📦 ' || trim(r.nome || ' ' || r.dose) || ' está acabando: restam ' ||
                  tg_qtd(r.estoque, r.unidade) || ' (' ||
                  case r.dias when 0 then 'acaba hoje' when 1 then 'acaba amanhã'
                              else 'acaba em ' || r.dias || ' dias' end || ').';
        if r.telegram_chat_id is not null then
          perform tg_enviar(r.telegram_chat_id, v_dose);
        end if;
        if r.cuidador_telegram_chat_id is not null then
          perform tg_enviar(r.cuidador_telegram_chat_id,
            coalesce(nullif(r.paciente, ''), 'Paciente') || ': ' || substr(v_dose, 3));
        end if;
      end if;
    end loop;
  end if;

  -- Limpeza: guarda só os últimos 30 dias de envios
  if v_min = 3 * 60 then
    delete from telegram_envios where data < v_hoje - 30;
  end if;
end;
$$;

-- /hoje: mesmo do arquivo 09, agora mostrando as doses recusadas
create or replace function public.tg_texto_hoje(p_uid uuid)
returns text
language plpgsql stable
set search_path = public
as $$
declare
  v_agora  timestamp := tg_agora();
  v_hoje   date := v_agora::date;
  v_min    int  := extract(hour from v_agora)::int * 60 + extract(minute from v_agora)::int;
  v_nome   text := (select nullif(nome, '') from perfis where usuario_id = p_uid);
  v_fuso   text := coalesce((select valor from configuracoes where chave = 'fuso'), 'America/Sao_Paulo');
  v_txt    text := '';
  v_total  int  := 0;
  v_feitas int  := 0;
  r        record;
begin
  for r in
    select m.nome, m.dose, h.horario, d.tomado_em, x.motivo,
           split_part(h.horario, ':', 1)::int * 60 + split_part(h.horario, ':', 2)::int as minuto
      from medicamentos m
      cross join lateral unnest(m.horarios) as h(horario)
      left join doses_tomadas d
        on d.medicamento_id = m.id and d.data = v_hoje and d.horario = h.horario
      left join doses_recusadas x
        on x.medicamento_id = m.id and x.data = v_hoje and x.horario = h.horario
     where m.usuario_id = p_uid and m.ativo and m.desde <= v_hoje and (m.ate is null or m.ate >= v_hoje)
     order by h.horario, m.nome
  loop
    v_total := v_total + 1;
    if r.tomado_em is not null then
      v_feitas := v_feitas + 1;
      v_txt := v_txt || '✅ ' || r.horario || '  ' || trim(r.nome || ' ' || r.dose) ||
               ' · tomado às ' || to_char(r.tomado_em at time zone v_fuso, 'HH24:MI') || chr(10);
    elsif r.motivo is not null then
      v_txt := v_txt || '🚫 ' || r.horario || '  ' || trim(r.nome || ' ' || r.dose) ||
               ' · não tomada (' || lower(r.motivo) || ')' || chr(10);
    elsif v_min >= r.minuto + 60 then
      v_txt := v_txt || '⚠️ ' || r.horario || '  ' || trim(r.nome || ' ' || r.dose) || ' · atrasado' || chr(10);
    elsif v_min >= r.minuto then
      v_txt := v_txt || '⏰ ' || r.horario || '  ' || trim(r.nome || ' ' || r.dose) || ' · é agora' || chr(10);
    else
      v_txt := v_txt || '🕒 ' || r.horario || '  ' || trim(r.nome || ' ' || r.dose) || chr(10);
    end if;
  end loop;

  if v_total = 0 then
    return '📅 ' || coalesce(v_nome || ': n', 'N') || 'enhum remédio para hoje.';
  end if;
  return '📅 Hoje, ' || to_char(v_hoje, 'DD/MM') || coalesce(' · ' || v_nome, '') || chr(10) ||
         v_feitas || ' de ' || v_total || ' doses tomadas' || chr(10) || chr(10) || v_txt;
end;
$$;

revoke execute on function public.marcar_dose(uuid, uuid, date, text, timestamptz, uuid) from public, anon, authenticated;
revoke execute on function public.telegram_tick() from public, anon, authenticated;
revoke execute on function public.tg_texto_hoje(uuid) from public, anon, authenticated;

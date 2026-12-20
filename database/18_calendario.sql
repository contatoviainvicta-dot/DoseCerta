-- DoseCerta · 18 · Calendário do tratamento e frequências das doses
-- Rode DEPOIS dos arquivos 01 a 17. Pode rodar de novo sem perder dados.
-- Atenção: se um dia rodar de novo o 05, 09, 11, 14 ou 16, rode este arquivo logo depois.
--
-- 1. Remédios com outras frequências, sempre contadas a partir do dia de início:
--    todos os dias · a cada N dias (dias alternados = 2, quinzenal = 15) · dias da semana ·
--    uma vez por mês · ciclos (N dias tomando e M dias de pausa).
--    Os lembretes do Telegram, o /hoje, o /compras, o aviso de remédio acabando e o resumo
--    dos cuidadores passam a seguir a frequência cadastrada.
-- 2. Vacinas na agenda de consultas e exames.

alter table public.medicamentos add column if not exists frequencia  text  not null default 'diaria';
alter table public.medicamentos add column if not exists intervalo   int   not null default 1;
alter table public.medicamentos add column if not exists dias_semana int[] not null default '{}';
alter table public.medicamentos add column if not exists dia_mes     int;
alter table public.medicamentos add column if not exists ciclo_uso   int;
alter table public.medicamentos add column if not exists ciclo_pausa int;

alter table public.medicamentos drop constraint if exists medicamentos_frequencia_check;
alter table public.medicamentos add constraint medicamentos_frequencia_check check (
  frequencia in ('diaria', 'intervalo', 'semanal', 'mensal', 'ciclo')
  and intervalo between 1 and 90
  and dias_semana <@ array[0, 1, 2, 3, 4, 5, 6]
  and (dia_mes is null or dia_mes between 1 and 31)
  and (ciclo_uso is null or ciclo_uso between 1 and 365)
  and (ciclo_pausa is null or ciclo_pausa between 0 and 365)
  and (frequencia <> 'semanal' or cardinality(dias_semana) > 0)
  and (frequencia <> 'ciclo' or ciclo_uso is not null)
);

-- Vacina como novo tipo de compromisso
do $$
declare c record;
begin
  for c in select conname from pg_constraint
            where conrelid = 'public.consultas'::regclass and contype = 'c'
              and pg_get_constraintdef(oid) ilike '%tipo%' loop
    execute format('alter table public.consultas drop constraint %I', c.conname);
  end loop;
end $$;
alter table public.consultas add constraint consultas_tipos_check
  check (tipo in ('consulta', 'exame', 'retorno', 'vacina'));

-- Tem dose neste dia? (mesma regra do app: core/modelos.py, frequencia_bate)
create or replace function public.med_programado(m public.medicamentos, p_dia date)
returns boolean
language sql stable
set search_path = public
as $$
  select p_dia >= m.desde and (m.ate is null or p_dia <= m.ate) and
    case m.frequencia
      when 'intervalo' then (p_dia - m.desde) % greatest(m.intervalo, 1) = 0
      when 'semanal' then (extract(isodow from p_dia)::int - 1) =
                          any(case when cardinality(m.dias_semana) > 0 then m.dias_semana
                                   else array[extract(isodow from m.desde)::int - 1] end)
      when 'mensal' then extract(day from p_dia)::int =
                         least(coalesce(m.dia_mes, extract(day from m.desde)::int),
                               extract(day from date_trunc('month', p_dia) + interval '1 month - 1 day')::int)
      when 'ciclo' then (p_dia - m.desde) % (greatest(coalesce(m.ciclo_uso, 1), 1) + greatest(coalesce(m.ciclo_pausa, 0), 0))
                        < greatest(coalesce(m.ciclo_uso, 1), 1)
      else true
    end
$$;

-- Quanto o remédio usa entre dois dias (inclusive), seguindo a frequência
create or replace function public.med_uso_entre(m public.medicamentos, p_ini date, p_fim date)
returns int
language sql stable
set search_path = public
as $$
  select (count(*) filter (where med_programado(m, g.d::date)))::int * m.qtd_por_dose * cardinality(m.horarios)
    from generate_series(p_ini, p_fim, interval '1 day') as g(d)
$$;

-- Quantos dias corridos o estoque cobre a partir de um dia (mesma regra do app: dias_estoque)
create or replace function public.med_dias_estoque(m public.medicamentos, p_dia date)
returns int
language plpgsql stable
set search_path = public
as $$
declare
  v_uso   int := m.qtd_por_dose * cardinality(m.horarios);
  v_resta int := m.estoque;
  v_d     date;
begin
  if coalesce(v_uso, 0) = 0 then
    return 730;
  end if;
  for i in 0..729 loop
    v_d := p_dia + i;
    if m.ate is not null and v_d > m.ate then
      return 730;                         -- o estoque dá até o fim do tratamento
    end if;
    if med_programado(m, v_d) then
      if v_resta < v_uso then
        return i;
      end if;
      v_resta := v_resta - v_uso;
    end if;
  end loop;
  return 730;
end;
$$;

-- Lembretes do Telegram: mesmo do arquivo 14, agora seguindo a frequência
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
                         and med_programado(m, v_hoje)          -- respeita a frequência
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
             med_dias_estoque(m, v_hoje) as dias
        from perfis p
        join medicamentos m on m.usuario_id = p.usuario_id and m.ativo
                           and (m.ate is null or m.ate >= v_hoje)
       where (p.telegram_chat_id is not null or p.cuidador_telegram_chat_id is not null)
         and med_dias_estoque(m, v_hoje) <= 3
         -- tratamento com prazo: só avisa se a caixa não dá até o último dia
         and (m.ate is null or m.estoque < med_uso_entre(m, v_hoje, m.ate))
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

-- /hoje: mesmo do arquivo 14, só com os remédios que têm dose hoje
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
       and med_programado(m, v_hoje)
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

-- /compras: mesmo do arquivo 09, com o uso conforme a frequência
create or replace function public.tg_texto_compras(p_uid uuid, p_dias int)
returns text
language plpgsql stable
set search_path = public
as $$
declare
  v_hoje  date := tg_agora()::date;
  v_nome  text := (select nullif(nome, '') from perfis where usuario_id = p_uid);
  v_txt   text := '';
  v_total int  := 0;
  r       record;
begin
  for r in
    select nome, dose, unidade, estoque, caixa, uso, dias_estoque,
           ceil(faltam::numeric / caixa)::int as caixas
      from (select m.nome, m.dose, m.unidade, m.estoque, m.caixa,
                   m.qtd_por_dose * cardinality(m.horarios) as uso,
                   med_dias_estoque(m, v_hoje) as dias_estoque,
                   med_uso_entre(m, v_hoje, least(v_hoje + p_dias - 1, coalesce(m.ate, v_hoje + p_dias - 1)))
                     - m.estoque as faltam
              from medicamentos m
             where m.usuario_id = p_uid and m.ativo and (m.ate is null or m.ate >= v_hoje)) x
     where faltam > 0
     order by dias_estoque, nome
  loop
    v_total := v_total + r.caixas;
    v_txt := v_txt || '• ' || trim(r.nome || ' ' || r.dose) || ': ' ||
             r.caixas || case when r.caixas = 1 then ' caixa' else ' caixas' end ||
             ' (' || tg_qtd(r.caixas * r.caixa, r.unidade) || ')' || chr(10) ||
             '   Restam ' || tg_qtd(r.estoque, r.unidade) || ' · ' ||
             case r.dias_estoque when 0 then 'acaba hoje' when 1 then 'acaba amanhã'
                                 else 'dá para ' || r.dias_estoque || ' dias' end || chr(10);
  end loop;

  if v_total = 0 then
    return '🛒 ' || coalesce(v_nome || ': n', 'N') || 'ada para comprar nos próximos ' || p_dias || ' dias. ' ||
           'O estoque de todos os remédios dá para o período.';
  end if;
  return '🛒 Lista de compras · DoseCerta' || chr(10) ||
         coalesce('Paciente: ' || v_nome || chr(10), '') ||
         'Para os próximos ' || p_dias || ' dias (a partir de ' || to_char(v_hoje, 'DD/MM') || '):' || chr(10) ||
         chr(10) || v_txt || chr(10) ||
         'Total: ' || v_total || case when v_total = 1 then ' caixa.' else ' caixas.' end || chr(10) ||
         'Depois da compra, toque em “Já comprei” na tela Estoque do app.';
end;
$$;

-- Resumo dos cuidadores: mesmo do arquivo 16, seguindo a frequência
create or replace function public.tg_texto_alertas(p_uid uuid)
returns text
language plpgsql stable
set search_path = public
as $$
declare
  v_fuso  text := coalesce((select valor from configuracoes where chave = 'fuso'), 'America/Sao_Paulo');
  v_agora timestamp := tg_agora();
  v_hoje  date := v_agora::date;
  v_ini   date;
  v_nome  text;
  v_pend  text := '';
  v_rec   text := '';
  v_pres  text := '';
  v_n     int;
  v_fora  int;
  r       record;
begin
  select nullif(nome, ''), greatest(iniciado_em, v_hoje - 7) into v_nome, v_ini from perfis where usuario_id = p_uid;
  v_ini := coalesce(v_ini, v_hoje - 7);

  -- 1. Doses de hoje sem registro há mais de 1 hora
  for r in
    select m.nome, m.dose, h.horario
      from medicamentos m cross join lateral unnest(m.horarios) as h(horario)
     where m.usuario_id = p_uid and m.ativo and m.desde <= v_hoje and (m.ate is null or m.ate >= v_hoje)
       and med_programado(m, v_hoje)
       and v_hoje + h.horario::time <= v_agora - interval '1 hour'
       and not exists (select 1 from doses_tomadas d
                        where d.medicamento_id = m.id and d.data = v_hoje and d.horario = h.horario)
       and not exists (select 1 from doses_recusadas x
                        where x.medicamento_id = m.id and x.data = v_hoje and x.horario = h.horario)
     order by h.horario, m.nome
  loop
    v_pend := v_pend || chr(10) || '• ' || r.horario || ' · ' || trim(r.nome || ' ' || r.dose);
  end loop;

  -- 2. Atrasos recorrentes nos últimos 7 dias (até ontem)
  for r in
    select m.nome, m.dose, h.horario,
           count(*) filter (where d.id is null) as sem,
           count(*) filter (where d.id is not null) as atraso
      from medicamentos m
      cross join lateral unnest(m.horarios) as h(horario)
      cross join lateral generate_series(v_ini, v_hoje - 1, interval '1 day') as g(dia)
      left join doses_tomadas d on d.medicamento_id = m.id and d.data = g.dia::date and d.horario = h.horario
     where m.usuario_id = p_uid and m.ativo
       and m.desde <= g.dia::date and (m.ate is null or m.ate >= g.dia::date)
       and med_programado(m, g.dia::date)
       and not exists (select 1 from doses_recusadas x
                        where x.medicamento_id = m.id and x.data = g.dia::date and x.horario = h.horario)
       and (d.id is null
            or (d.tomado_em at time zone v_fuso) > g.dia::date + h.horario::time + interval '1 hour')
     group by m.id, m.nome, m.dose, h.horario
    having count(*) >= 3
     order by count(*) desc, h.horario
  loop
    v_rec := v_rec || chr(10) || '• ' || trim(r.nome || ' ' || r.dose) || ' das ' || r.horario || ': ' ||
             (r.sem + r.atraso) || ' vezes' || ' (' ||
             concat_ws(' e ', case when r.atraso > 0 then r.atraso || ' com atraso' end,
                              case when r.sem > 0 then r.sem || ' sem registro' end) || ')';
  end loop;

  -- 3. Pressão fora da referência nas últimas 24 horas
  select count(*), count(*) filter (where valor1 >= 140 or valor2 >= 90) into v_n, v_fora
    from sinais_vitais where usuario_id = p_uid and tipo = 'pressao' and medido_em >= now() - interval '24 hours';
  if v_fora > 0 then
    select '• ' || v_fora || ' de ' || v_n || case when v_n = 1 then ' medida' else ' medidas' end ||
           ' fora da referência (abaixo de 140/90). Última: ' || valor1 || '/' || valor2 || ' às ' ||
           to_char(medido_em at time zone v_fuso, 'HH24:MI') || '.'
      into v_pres
      from sinais_vitais
     where usuario_id = p_uid and tipo = 'pressao' and medido_em >= now() - interval '24 hours'
       and (valor1 >= 140 or valor2 >= 90)
     order by medido_em desc limit 1;
  end if;

  if v_pend = '' and v_rec = '' and coalesce(v_pres, '') = '' then
    return null;
  end if;
  return '🔔 Resumo do dia' || coalesce(' · ' || v_nome, '') ||
         case when v_pend <> '' then chr(10) || chr(10) || '⏰ Doses de hoje ainda sem registro:' || v_pend else '' end ||
         case when v_rec <> '' then chr(10) || chr(10) || '🔁 Atrasos recorrentes nos últimos 7 dias:' || v_rec else '' end ||
         case when v_pres <> '' then chr(10) || chr(10) || '❤️ Pressão arterial nas últimas 24 horas:' || chr(10) || v_pres else '' end ||
         chr(10) || chr(10) || 'Alertas informativos, com base nos registros do app. ' ||
         'Converse com o médico antes de qualquer mudança no tratamento.';
end;
$$;

-- Texto de uma consulta: mesmo do arquivo 11, agora com vacina
create or replace function public.tg_texto_consulta(c public.consultas, p_quando text)
returns text
language sql stable
set search_path = public
as $$
  select p_quando || ' tem ' ||
         case c.tipo when 'exame' then 'exame' when 'retorno' then 'retorno' when 'vacina' then 'vacina'
                     else 'consulta' end ||
         coalesce(' às ' || c.hora, '') || chr(10) ||
         c.titulo ||
         case when c.local <> '' then chr(10) || '📍 ' || c.local else '' end ||
         case when c.observacao <> '' then chr(10) || '📝 ' || c.observacao else '' end
$$;

-- Avisos de consultas: mesmo do arquivo 11 (dica do relatório só para consulta e retorno)
create or replace function public.consultas_tick()
returns void
language plpgsql
set search_path = public
as $$
declare
  v_agora timestamp := tg_agora();
  v_hoje  date := v_agora::date;
  v_hora  text := to_char(v_agora, 'HH24:MI');
  v_nome  text;
  v_texto text;
  v_chat  bigint;
  c       public.consultas;
begin
  if not pg_try_advisory_xact_lock(55051) then
    return;
  end if;

  -- Véspera, a partir das 18h
  if v_hora >= '18:00' then
    for c in select * from consultas where data = v_hoje + 1 and aviso_vespera_em is null loop
      v_nome := (select nullif(nome, '') from perfis where usuario_id = c.usuario_id);
      v_texto := '🗓️ ' || tg_texto_consulta(c, 'Amanhã') ||
                 coalesce(chr(10) || chr(10) || 'Paciente: ' || v_nome, '') ||
                 case when c.tipo in ('consulta', 'retorno') then chr(10) ||
                   'Dica: no app, abra Relatórios e gere o PDF para levar ao médico.' else '' end;
      for v_chat in select * from tg_destinos(c.usuario_id) loop
        perform tg_enviar(v_chat, v_texto);
      end loop;
      update consultas set aviso_vespera_em = now() where id = c.id;
    end loop;
  end if;

  -- No dia: 2 horas antes (ou às 7h se não tiver horário), só enquanto não passou
  for c in
    select * from consultas
     where data = v_hoje and aviso_dia_em is null
       and ((hora is null and v_hora >= '07:00')
            or (hora is not null and v_hora < hora
                and v_agora >= v_hoje + hora::time - interval '2 hours'))
  loop
    v_nome := (select nullif(nome, '') from perfis where usuario_id = c.usuario_id);
    v_texto := '⏰ ' || tg_texto_consulta(c, 'Hoje') || coalesce(chr(10) || chr(10) || 'Paciente: ' || v_nome, '');
    for v_chat in select * from tg_destinos(c.usuario_id) loop
      perform tg_enviar(v_chat, v_texto);
    end loop;
    update consultas set aviso_dia_em = now() where id = c.id;
  end loop;
end;
$$;

revoke execute on function public.med_programado(public.medicamentos, date) from public, anon, authenticated;
revoke execute on function public.med_uso_entre(public.medicamentos, date, date) from public, anon, authenticated;
revoke execute on function public.med_dias_estoque(public.medicamentos, date) from public, anon, authenticated;
revoke execute on function public.telegram_tick() from public, anon, authenticated;
revoke execute on function public.tg_texto_hoje(uuid) from public, anon, authenticated;
revoke execute on function public.tg_texto_compras(uuid, int) from public, anon, authenticated;
revoke execute on function public.tg_texto_alertas(uuid) from public, anon, authenticated;
revoke execute on function public.tg_texto_consulta(public.consultas, text) from public, anon, authenticated;
revoke execute on function public.consultas_tick() from public, anon, authenticated;

-- DoseCerta · 16 · Alertas inteligentes para cuidadores (resumo diário no Telegram)
-- Rode DEPOIS dos arquivos 01 a 15. Pode rodar de novo sem perder dados.
--
-- Todo dia, a partir das 19h, quem cuida recebe no Telegram um resumo SÓ se houver algo a ver:
--   • doses de hoje ainda sem registro (mais de 1 hora depois do horário);
--   • atrasos recorrentes: mesmo remédio e horário com atraso ou sem registro 3 vezes ou mais
--     nos últimos 7 dias;
--   • medidas de pressão fora da referência (abaixo de 140/90) nas últimas 24 horas.
-- Remédio acabando e consultas próximas já têm aviso próprio (arquivos 05 e 11).
-- Recebem: o Telegram do cuidador (tela Rede) e os cuidadores da conta compartilhada que
-- conectaram o próprio Telegram. Segue a opção "Avisar o cuidador" do paciente.
-- Os alertas são informativos: não sugerem mudança de dose nem suspensão de remédio.

-- Um resumo por paciente por dia
create table if not exists public.alertas_envios (
  usuario_id  uuid not null references public.usuarios (id) on delete cascade,
  dia         date not null,
  enviado_em  timestamptz not null default now(),
  primary key (usuario_id, dia)
);
alter table public.alertas_envios enable row level security;
revoke all on public.alertas_envios from anon, authenticated;

-- Telegram de quem cuida (sem o do próprio paciente)
create or replace function public.tg_destinos_cuidadores(p_uid uuid)
returns setof bigint
language sql stable
set search_path = public
as $$
  select cuidador_telegram_chat_id from perfis
   where usuario_id = p_uid and cuidador_telegram_chat_id is not null
  union
  select p.telegram_chat_id from acessos a join perfis p on p.usuario_id = a.cuidador_id
   where a.paciente_id = p_uid and p.telegram_chat_id is not null
  except
  select telegram_chat_id from perfis where usuario_id = p_uid and telegram_chat_id is not null
$$;

-- Texto do resumo de um paciente (null = nada a avisar)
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

-- Roda a cada 5 minutos: a partir das 19h manda o resumo do dia (uma vez por paciente)
create or replace function public.alertas_tick()
returns void
language plpgsql
set search_path = public
as $$
declare
  v_agora timestamp := tg_agora();
  v_hoje  date := v_agora::date;
  v_texto text;
  v_chat  bigint;
  r       record;
begin
  if not pg_try_advisory_xact_lock(55053) then
    return;
  end if;
  if to_char(v_agora, 'HH24:MI') < '19:00' then
    return;
  end if;
  for r in
    select p.usuario_id from perfis p
     where p.iniciado_em is not null and p.alerta_cuidador
       and exists (select 1 from tg_destinos_cuidadores(p.usuario_id))
       and not exists (select 1 from alertas_envios e where e.usuario_id = p.usuario_id and e.dia = v_hoje)
  loop
    insert into alertas_envios (usuario_id, dia) values (r.usuario_id, v_hoje);  -- anota mesmo sem nada a avisar
    v_texto := tg_texto_alertas(r.usuario_id);
    continue when v_texto is null;
    for v_chat in select * from tg_destinos_cuidadores(r.usuario_id) loop
      perform tg_enviar(v_chat, v_texto);
    end loop;
  end loop;
  -- guarda só os últimos 30 dias
  delete from alertas_envios where dia < v_hoje - 30;
end;
$$;

revoke execute on function public.tg_destinos_cuidadores(uuid) from public, anon, authenticated;
revoke execute on function public.tg_texto_alertas(uuid) from public, anon, authenticated;
revoke execute on function public.alertas_tick() from public, anon, authenticated;

select cron.schedule('dosecerta-alertas', '*/5 * * * *', 'select public.alertas_tick()');

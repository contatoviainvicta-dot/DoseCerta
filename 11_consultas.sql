-- DoseCerta · 11 · Consultas e exames, com aviso no Telegram
-- Rode DEPOIS dos arquivos 01 a 10. Pode rodar de novo sem perder dados.
-- Atenção: se um dia rodar o 09_comandos.sql de novo, rode este arquivo logo depois.
--
-- O robô avisa na véspera (a partir das 18h) e no dia (2 horas antes, ou às 7h se não
-- tiver horário). O aviso vai para o Telegram do paciente, do cuidador do convite do
-- Telegram e de quem acompanha pela conta compartilhada. No Telegram: /consultas.

create table if not exists public.consultas (
  id               uuid primary key default gen_random_uuid(),
  usuario_id       uuid not null references public.usuarios (id) on delete cascade,
  tipo             text not null default 'consulta' check (tipo in ('consulta', 'exame', 'retorno')),
  titulo           text not null check (length(trim(titulo)) > 0),
  data             date not null,
  hora             text check (hora is null or hora ~ '^[0-2][0-9]:[0-5][0-9]$'),
  local            text not null default '',
  observacao       text not null default '',
  aviso_vespera_em timestamptz,
  aviso_dia_em     timestamptz,
  criado_em        timestamptz not null default now()
);
create index if not exists consultas_usuario_idx on public.consultas (usuario_id, data);
create index if not exists consultas_data_idx on public.consultas (data);

alter table public.consultas enable row level security;
revoke all on public.consultas from anon, authenticated;

-- Para quem mandar os avisos de uma conta (sem repetir)
create or replace function public.tg_destinos(p_uid uuid)
returns setof bigint
language sql stable
set search_path = public
as $$
  select telegram_chat_id from perfis
   where usuario_id = p_uid and telegram_chat_id is not null and lembrete_telegram
  union
  select cuidador_telegram_chat_id from perfis
   where usuario_id = p_uid and cuidador_telegram_chat_id is not null
  union
  select p.telegram_chat_id from acessos a join perfis p on p.usuario_id = a.cuidador_id
   where a.paciente_id = p_uid and p.telegram_chat_id is not null
$$;

-- Texto de uma consulta (usado nos avisos e no /consultas)
create or replace function public.tg_texto_consulta(c public.consultas, p_quando text)
returns text
language sql stable
set search_path = public
as $$
  select p_quando || ' tem ' ||
         case c.tipo when 'exame' then 'exame' when 'retorno' then 'retorno' else 'consulta' end ||
         coalesce(' às ' || c.hora, '') || chr(10) ||
         c.titulo ||
         case when c.local <> '' then chr(10) || '📍 ' || c.local else '' end ||
         case when c.observacao <> '' then chr(10) || '📝 ' || c.observacao else '' end
$$;

-- Roda a cada 5 minutos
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
                 case when c.tipo <> 'exame' then chr(10) ||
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

-- Próximas consultas de uma conta (para o /consultas)
create or replace function public.tg_texto_consultas(p_uid uuid)
returns text
language plpgsql stable
set search_path = public
as $$
declare
  v_hoje date := tg_agora()::date;
  v_nome text := (select nullif(nome, '') from perfis where usuario_id = p_uid);
  v_txt  text := '';
  c      public.consultas;
begin
  for c in select * from consultas where usuario_id = p_uid and data >= v_hoje
            order by data, hora nulls last limit 8 loop
    v_txt := v_txt || chr(10) || '• ' ||
             case when c.data = v_hoje then 'Hoje'
                  when c.data = v_hoje + 1 then 'Amanhã'
                  else to_char(c.data, 'DD/MM') end ||
             coalesce(' ' || c.hora, '') || ' · ' || c.titulo ||
             case when c.local <> '' then ' (' || c.local || ')' else '' end;
  end loop;
  if v_txt = '' then
    return '🗓️ ' || coalesce(v_nome || ': n', 'N') || 'enhuma consulta ou exame marcado. Cadastre no app, na tela Relatórios.';
  end if;
  return '🗓️ Próximas consultas e exames' || coalesce(' · ' || v_nome, '') || chr(10) || v_txt;
end;
$$;

-- Comandos do robô (mesmo do arquivo 09, agora com /consultas)
create or replace function public.tg_comando(p_chat bigint, p_texto text)
returns boolean
language plpgsql
set search_path = public
as $$
declare
  v_cmd   text := lower(split_part(split_part(p_texto, ' ', 1), '@', 1));   -- "/compras@robo 15" -> "/compras"
  v_arg   text := trim(substr(p_texto, length(split_part(p_texto, ' ', 1)) + 1));
  v_dias  int  := 30;
  v_achou boolean := false;
  r       record;
begin
  if v_cmd in ('/ajuda', '/help', '/start') then
    perform tg_enviar(p_chat,
      'Comandos do DoseCerta:' || chr(10) ||
      '/hoje · doses de hoje (tomadas e pendentes)' || chr(10) ||
      '/compras · lista de compras para 30 dias' || chr(10) ||
      '/compras 15 · para outro número de dias (de 7 a 90)' || chr(10) ||
      '/consultas · próximas consultas e exames' || chr(10) ||
      '/parar · desligar as mensagens');
    return true;
  end if;
  if v_cmd not in ('/hoje', '/compras', '/consultas') then
    return false;
  end if;
  if v_cmd = '/compras' and v_arg ~ '^[0-9]{1,3}' then
    v_dias := least(greatest(substring(v_arg from '^[0-9]{1,3}')::int, 7), 90);
  end if;

  -- O mesmo chat pode ser do paciente e/ou de cuidador de uma ou mais pessoas
  for r in
    select usuario_id from perfis where telegram_chat_id = p_chat
    union
    select usuario_id from perfis where cuidador_telegram_chat_id = p_chat
    union
    select a.paciente_id from acessos a join perfis p on p.usuario_id = a.cuidador_id
     where p.telegram_chat_id = p_chat
  loop
    v_achou := true;
    perform tg_enviar(p_chat, case v_cmd when '/hoje' then tg_texto_hoje(r.usuario_id)
                                         when '/consultas' then tg_texto_consultas(r.usuario_id)
                                         else tg_texto_compras(r.usuario_id, v_dias) end);
  end loop;

  if not v_achou then
    perform tg_enviar(p_chat, 'Este Telegram não está conectado a nenhuma conta do DoseCerta. ' ||
      'No app, abra a tela Rede e toque em "Conectar meu Telegram".');
  end if;
  return true;
end;
$$;

revoke execute on function public.tg_destinos(uuid) from public, anon, authenticated;
revoke execute on function public.tg_texto_consulta(public.consultas, text) from public, anon, authenticated;
revoke execute on function public.consultas_tick() from public, anon, authenticated;
revoke execute on function public.tg_texto_consultas(uuid) from public, anon, authenticated;
revoke execute on function public.tg_comando(bigint, text) from public, anon, authenticated;

select cron.schedule('dosecerta-consultas', '*/5 * * * *', 'select public.consultas_tick()');

-- Atualiza o menu "/" do Telegram
select public.tg_chamar('setMyCommands', jsonb_build_object('commands', jsonb_build_array(
  jsonb_build_object('command', 'hoje',      'description', 'Doses de hoje'),
  jsonb_build_object('command', 'compras',   'description', 'Lista de compras (30 dias)'),
  jsonb_build_object('command', 'consultas', 'description', 'Próximas consultas e exames'),
  jsonb_build_object('command', 'ajuda',     'description', 'Ver os comandos'),
  jsonb_build_object('command', 'parar',     'description', 'Desligar as mensagens')
)));

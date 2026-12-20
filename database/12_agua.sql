-- DoseCerta · 12 · Água: lembrete pelo Telegram e contador de copos
-- Rode DEPOIS dos arquivos 01 a 11. Pode rodar de novo sem perder dados.
-- Atenção: se um dia rodar o 09 ou o 11 de novo, rode este arquivo logo depois.
--
-- Quem ligou "Lembrete de hidratação" (tela Rede) e conectou o Telegram recebe, das 8h às 20h,
-- um aviso a cada 2 horas com o botão "Bebi um copo". Ao chegar na meta do dia, os avisos param.
-- No Telegram: /agua marca um copo. Só a própria pessoa recebe (cuidadores não).

alter table public.perfis add column if not exists agua_meta     int not null default 8;
alter table public.perfis add column if not exists agua_aviso_em timestamptz;

create table if not exists public.agua (
  usuario_id    uuid not null references public.usuarios (id) on delete cascade,
  dia           date not null,
  copos         int  not null default 0 check (copos >= 0),
  atualizado_em timestamptz not null default now(),
  primary key (usuario_id, dia)
);
alter table public.agua enable row level security;
revoke all on public.agua from anon, authenticated;

-- Soma (ou tira) copos do dia e devolve o total
create or replace function public.agua_somar(p_usuario uuid, p_dia date, p_delta int)
returns int
language sql
set search_path = public
as $$
  insert into agua (usuario_id, dia, copos) values (p_usuario, p_dia, greatest(p_delta, 0))
  on conflict (usuario_id, dia) do update
     set copos = least(greatest(agua.copos + p_delta, 0), 40), atualizado_em = now()
  returning copos
$$;

-- "💧💧💧○○○○○ 3 de 8 copos"
create or replace function public.tg_texto_agua(p_copos int, p_meta int)
returns text
language sql immutable
as $$
  select repeat('💧', least(p_copos, p_meta)) || repeat('○', greatest(p_meta - p_copos, 0)) ||
         ' ' || p_copos || ' de ' || p_meta || ' copos' ||
         case when p_copos >= p_meta then ' · meta do dia alcançada! 🎉' else '' end
$$;

-- Toque no botão "Bebi um copo"
create or replace function public.tg_agua_botao(p_chat bigint, p_cb jsonb)
returns text
language plpgsql
set search_path = public
as $$
declare
  v_agora timestamp := tg_agora();
  r       record;
  v_n     int;
  v_ok    boolean := false;
begin
  for r in select usuario_id, agua_meta from perfis where telegram_chat_id = p_chat loop
    v_n := agua_somar(r.usuario_id, v_agora::date, 1);
    v_ok := true;
  end loop;
  if not v_ok then
    return 'Não consegui registrar. Marque pelo app.';
  end if;
  -- troca a mensagem (e tira o botão, para não marcar duas vezes)
  perform tg_chamar('editMessageText', jsonb_build_object(
    'chat_id', p_chat,
    'message_id', p_cb -> 'message' -> 'message_id',
    'text', '💧 Copo registrado às ' || to_char(v_agora, 'HH24:MI') || chr(10) || tg_texto_agua(v_n, r.agua_meta)));
  return 'Copo registrado';
end;
$$;

-- Comando /agua (e /agua 2)
create or replace function public.tg_agua_comando(p_chat bigint, p_arg text)
returns void
language plpgsql
set search_path = public
as $$
declare
  v_qtd  int := 1;
  v_ok   boolean := false;
  r      record;
  v_n    int;
begin
  if p_arg ~ '^[0-9]{1,2}' then
    v_qtd := least(substring(p_arg from '^[0-9]{1,2}')::int, 5);
  end if;
  for r in select usuario_id, agua_meta from perfis where telegram_chat_id = p_chat loop
    v_ok := true;
    v_n := agua_somar(r.usuario_id, tg_agora()::date, v_qtd);
    perform tg_enviar(p_chat,
      case when v_qtd = 0 then '💧 Água hoje' when v_qtd = 1 then '💧 Copo registrado'
           else '💧 ' || v_qtd || ' copos registrados' end || chr(10) ||
      tg_texto_agua(v_n, r.agua_meta) ||
      case when v_qtd > 0 then chr(10) || 'Marcou a mais? Ajuste no app, na tela Hoje.' else '' end);
  end loop;
  if not v_ok then
    perform tg_enviar(p_chat, 'O contador de água é só para o seu próprio Telegram. ' ||
      'No app, abra a tela Rede e toque em "Conectar meu Telegram".');
  end if;
end;
$$;

-- Roda a cada 5 minutos: lembra de beber água a cada 2 horas, das 8h às 20h
create or replace function public.agua_tick()
returns void
language plpgsql
set search_path = public
as $$
declare
  v_agora timestamp := tg_agora();
  v_hoje  date := v_agora::date;
  r       record;
begin
  if not pg_try_advisory_xact_lock(55052) then
    return;
  end if;
  if to_char(v_agora, 'HH24:MI') < '08:00' or to_char(v_agora, 'HH24:MI') >= '20:00' then
    return;
  end if;

  for r in
    select p.usuario_id, p.telegram_chat_id, p.agua_meta, p.agua_aviso_em,
           coalesce(a.copos, 0) as copos, case when a.copos > 0 then a.atualizado_em end as ultimo_copo
      from perfis p
      left join agua a on a.usuario_id = p.usuario_id and a.dia = v_hoje
     where p.lembrete_agua and p.lembrete_telegram and p.telegram_chat_id is not null
       and p.iniciado_em is not null
  loop
    continue when r.copos >= r.agua_meta;
    -- 2 horas depois do último aviso ou do último copo marcado
    continue when greatest(r.agua_aviso_em, r.ultimo_copo) > now() - interval '2 hours';
    perform tg_enviar(r.telegram_chat_id,
      '💧 Hora de beber um copo de água.' || chr(10) || tg_texto_agua(r.copos, r.agua_meta),
      jsonb_build_array(jsonb_build_array(jsonb_build_object(
        'text', '💧 Bebi um copo', 'callback_data', 'a|' || v_hoje))));
    update perfis set agua_aviso_em = now() where usuario_id = r.usuario_id;
  end loop;
end;
$$;

-- Robô: mesmo do arquivo 09, agora com o botão "Bebi um copo"
create or replace function public.telegram_processar(p_upd jsonb)
returns void
language plpgsql
set search_path = public
as $$
declare
  v_msg    jsonb := p_upd -> 'message';
  v_cb     jsonb := p_upd -> 'callback_query';
  v_chat   bigint;
  v_texto  text;
  v_codigo text;
  v_nome   text;
  v_partes text[];
  v_uid    uuid;
  v_hora   text;
  v_aviso  text := 'Não consegui registrar. Marque pelo app.';
  v_fuso   text := coalesce((select valor from configuracoes where chave = 'fuso'), 'America/Sao_Paulo');
begin
  if v_msg is not null then
    v_chat  := (v_msg -> 'chat' ->> 'id')::bigint;
    v_texto := trim(coalesce(v_msg ->> 'text', ''));

    if v_texto like '/start %' then
      v_codigo := trim(substr(v_texto, 7));
      if v_codigo like 'p%' then
        update perfis set telegram_chat_id = v_chat, telegram_codigo = null
         where telegram_codigo = v_codigo returning nome into v_nome;
        if found then
          perform tg_enviar(v_chat, 'Pronto' || coalesce(', ' || nullif(v_nome, ''), '') || '! ' ||
            'Vou te lembrar de cada remédio na hora certa. Quando tomar, toque em "Tomei".' || chr(10) ||
            'Envie /hoje para ver as doses do dia e /compras para a lista de compras. ' ||
            'Para parar, envie /parar.');
          return;
        end if;
      elsif v_codigo like 'c%' then
        update perfis set cuidador_telegram_chat_id = v_chat, cuidador_telegram_codigo = null
         where cuidador_telegram_codigo = v_codigo returning nome into v_nome;
        if found then
          perform tg_enviar(v_chat, 'Pronto! Você vai receber um aviso aqui quando ' ||
            coalesce(nullif(v_nome, ''), 'a pessoa que você cuida') ||
            ' atrasar um remédio mais de 1 hora ou quando um remédio estiver acabando.' || chr(10) ||
            'Envie /hoje para ver as doses do dia e /compras para a lista de compras. ' ||
            'Para parar, envie /parar.');
          return;
        end if;
      end if;
      perform tg_enviar(v_chat, 'Este link de conexão não vale mais. No DoseCerta, abra a tela Rede, ' ||
        'toque em "Conectar Telegram" e use o link novo.');

    elsif lower(v_texto) in ('/parar', '/stop') then
      update perfis set telegram_chat_id = null where telegram_chat_id = v_chat;
      update perfis set cuidador_telegram_chat_id = null where cuidador_telegram_chat_id = v_chat;
      perform tg_enviar(v_chat, 'Lembretes desligados. Para voltar, conecte de novo pelo app DoseCerta.');

    elsif not tg_comando(v_chat, v_texto) then
      perform tg_enviar(v_chat, 'Eu envio os lembretes do DoseCerta. Quando chegar um lembrete, ' ||
        'toque em "Tomei" depois de tomar o remédio.' || chr(10) ||
        'Comandos: /hoje, /compras, /consultas, /agua, /ajuda e /parar.');
    end if;

  elsif v_cb is not null then
    v_chat   := (v_cb -> 'message' -> 'chat' ->> 'id')::bigint;
    v_partes := string_to_array(coalesce(v_cb ->> 'data', ''), '|');

    if v_partes[1] = 'a' then
      v_aviso := tg_agua_botao(v_chat, v_cb);
    elsif v_partes[1] = 't' and cardinality(v_partes) = 4 then
      select p.usuario_id into v_uid
        from perfis p join medicamentos m on m.usuario_id = p.usuario_id
       where p.telegram_chat_id = v_chat and m.id = v_partes[2]::uuid;
      if found then
        perform marcar_dose(v_uid, v_partes[2]::uuid, v_partes[3]::date, v_partes[4], now());
        v_aviso := 'Dose registrada';
        v_hora := to_char(now() at time zone v_fuso, 'HH24:MI');
        perform tg_chamar('editMessageText', jsonb_build_object(
          'chat_id', v_chat,
          'message_id', v_cb -> 'message' -> 'message_id',
          'text', coalesce(v_cb -> 'message' ->> 'text', '') || chr(10) || chr(10) || '✅ Tomado às ' || v_hora));
      end if;
    end if;
    perform tg_chamar('answerCallbackQuery', jsonb_build_object('callback_query_id', v_cb ->> 'id', 'text', v_aviso));
  end if;
end;
$$;

-- Comandos do robô: mesmo do arquivo 11, agora com /agua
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
      '/agua · marcar um copo de água (/agua 2 marca dois)' || chr(10) ||
      '/parar · desligar as mensagens');
    return true;
  end if;
  if v_cmd in ('/agua', '/água') then
    perform tg_agua_comando(p_chat, v_arg);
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

revoke execute on function public.agua_somar(uuid, date, int) from public, anon, authenticated;
revoke execute on function public.tg_agua_botao(bigint, jsonb) from public, anon, authenticated;
revoke execute on function public.tg_agua_comando(bigint, text) from public, anon, authenticated;
revoke execute on function public.agua_tick() from public, anon, authenticated;
revoke execute on function public.telegram_processar(jsonb) from public, anon, authenticated;
revoke execute on function public.tg_comando(bigint, text) from public, anon, authenticated;
revoke execute on function public.tg_texto_agua(int, int) from public, anon, authenticated;

select cron.schedule('dosecerta-agua', '*/5 * * * *', 'select public.agua_tick()');

-- Atualiza o menu "/" do Telegram
select public.tg_chamar('setMyCommands', jsonb_build_object('commands', jsonb_build_array(
  jsonb_build_object('command', 'hoje',      'description', 'Doses de hoje'),
  jsonb_build_object('command', 'agua',      'description', 'Marcar um copo de água'),
  jsonb_build_object('command', 'compras',   'description', 'Lista de compras (30 dias)'),
  jsonb_build_object('command', 'consultas', 'description', 'Próximas consultas e exames'),
  jsonb_build_object('command', 'ajuda',     'description', 'Ver os comandos'),
  jsonb_build_object('command', 'parar',     'description', 'Desligar as mensagens')
)));

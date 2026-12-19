-- DoseCerta · 05 · Lembretes pelo Telegram
-- Rode DEPOIS dos arquivos 01 a 04. Pode rodar de novo sem perder dados.
--
-- Como funciona: a cada 30 segundos o próprio Supabase (pg_cron) roda telegram_tick():
--   1. lê o que chegou no robô (pg_net + getUpdates): conexões e toques no botão "Tomei";
--   2. envia o lembrete na hora da dose, repete após 30 min e avisa o cuidador após 1 hora;
--   3. uma vez por dia (a partir das 9h) avisa remédio acabando.
--
-- Depois de rodar este arquivo, guarde o token e o nome do robô (veja o final do arquivo).

create extension if not exists pg_net;
create extension if not exists pg_cron;

-- Configurações guardadas no banco (token do robô etc.). Só o app/servidor lê.
create table if not exists public.configuracoes (
  chave  text primary key,
  valor  text not null
);

-- Ligação de cada conta com o Telegram
alter table public.perfis add column if not exists telegram_chat_id          bigint;
alter table public.medicamentos add column if not exists ate date;   -- último dia (arquivo 06)
alter table public.perfis add column if not exists telegram_codigo           text unique;
alter table public.perfis add column if not exists lembrete_telegram         boolean not null default true;
alter table public.perfis add column if not exists cuidador_telegram_chat_id bigint;
alter table public.perfis add column if not exists cuidador_telegram_codigo  text unique;

-- Mensagens já enviadas (para não mandar a mesma duas vezes)
create table if not exists public.telegram_envios (
  usuario_id      uuid not null references public.usuarios (id) on delete cascade,
  medicamento_id  uuid not null references public.medicamentos (id) on delete cascade,
  data            date not null,
  horario         text not null default '',
  tipo            text not null check (tipo in ('lembrete', 'repeticao', 'cuidador', 'estoque')),
  enviado_em      timestamptz not null default now(),
  primary key (medicamento_id, data, horario, tipo)
);

-- Onde paramos de ler o robô
create table if not exists public.telegram_estado (
  id             smallint primary key default 1 check (id = 1),
  ultimo_update  bigint not null default 0,
  pedido_id      bigint,
  pedido_em      timestamptz
);
insert into public.telegram_estado (id) values (1) on conflict (id) do nothing;

-- Chama um método da API do Telegram (o envio acontece logo depois, em segundo plano)
create or replace function public.tg_chamar(p_metodo text, p_corpo jsonb)
returns bigint
language plpgsql
set search_path = public
as $$
declare
  v_token text := (select valor from configuracoes where chave = 'telegram_token');
begin
  if v_token is null then
    return null;
  end if;
  return net.http_post(
    url := 'https://api.telegram.org/bot' || v_token || '/' || p_metodo,
    body := p_corpo,
    headers := '{"Content-Type": "application/json"}'::jsonb,
    timeout_milliseconds := 10000
  );
end;
$$;

create or replace function public.tg_enviar(p_chat bigint, p_texto text, p_botoes jsonb default null)
returns void
language plpgsql
set search_path = public
as $$
declare
  v_corpo jsonb := jsonb_build_object('chat_id', p_chat, 'text', p_texto);
begin
  if p_botoes is not null then
    v_corpo := v_corpo || jsonb_build_object('reply_markup', jsonb_build_object('inline_keyboard', p_botoes));
  end if;
  perform tg_chamar('sendMessage', v_corpo);
end;
$$;

create or replace function public.tg_qtd(p_qtd int, p_unidade text)
returns text
language sql immutable
as $$ select p_qtd || ' ' || p_unidade || case when p_qtd > 1 then 's' else '' end $$;

-- Trata uma mensagem ou um toque de botão que chegou no robô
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

    if v_texto like '/start%' then
      v_codigo := trim(substr(v_texto, 7));
      if v_codigo like 'p%' then
        update perfis set telegram_chat_id = v_chat, telegram_codigo = null
         where telegram_codigo = v_codigo returning nome into v_nome;
        if found then
          perform tg_enviar(v_chat, 'Pronto' || coalesce(', ' || nullif(v_nome, ''), '') || '! ' ||
            'Vou te lembrar de cada remédio na hora certa. Quando tomar, toque em "Tomei".' || chr(10) ||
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
            'Para parar, envie /parar.');
          return;
        end if;
      end if;
      perform tg_enviar(v_chat, 'Este link de conexão não vale mais. No DoseCerta, abra a tela Rede, ' ||
        'toque em "Conectar Telegram" e use o link novo.');

    elsif v_texto in ('/parar', '/stop') then
      update perfis set telegram_chat_id = null where telegram_chat_id = v_chat;
      update perfis set cuidador_telegram_chat_id = null where cuidador_telegram_chat_id = v_chat;
      perform tg_enviar(v_chat, 'Lembretes desligados. Para voltar, conecte de novo pelo app DoseCerta.');

    else
      perform tg_enviar(v_chat, 'Eu envio os lembretes do DoseCerta. Quando chegar um lembrete, ' ||
        'toque em "Tomei" depois de tomar o remédio. Para parar, envie /parar.');
    end if;

  elsif v_cb is not null then
    v_chat   := (v_cb -> 'message' -> 'chat' ->> 'id')::bigint;
    v_partes := string_to_array(coalesce(v_cb ->> 'data', ''), '|');

    if v_partes[1] = 't' and cardinality(v_partes) = 4 then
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

-- Registra o envio; devolve true só na primeira vez
create or replace function public.tg_registrar(p_uid uuid, p_med uuid, p_data date, p_horario text, p_tipo text)
returns boolean
language plpgsql
set search_path = public
as $$
declare
  v_n int;
begin
  insert into telegram_envios (usuario_id, medicamento_id, data, horario, tipo)
  values (p_uid, p_med, p_data, p_horario, p_tipo)
  on conflict do nothing;
  get diagnostics v_n = row_count;
  return v_n > 0;
end;
$$;

-- O "relógio": roda a cada 30 segundos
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

-- Segurança: igual aos arquivos 03 e 04, só o servidor acessa
alter table public.configuracoes   enable row level security;
alter table public.telegram_envios enable row level security;
alter table public.telegram_estado enable row level security;

revoke execute on function public.tg_chamar(text, jsonb)              from public, anon, authenticated;
revoke execute on function public.tg_enviar(bigint, text, jsonb)      from public, anon, authenticated;
revoke execute on function public.tg_qtd(int, text)                   from public, anon, authenticated;
revoke execute on function public.telegram_processar(jsonb)           from public, anon, authenticated;
revoke execute on function public.tg_registrar(uuid, uuid, date, text, text) from public, anon, authenticated;
revoke execute on function public.telegram_tick()                     from public, anon, authenticated;

-- Agenda o relógio (se já existir, só atualiza)
select cron.schedule('dosecerta-telegram', '30 seconds', 'select public.telegram_tick()');

-- ===================================================================================
-- DEPOIS de criar o robô no @BotFather, rode SÓ as linhas abaixo, com os seus dados
-- (tire os dois traços do começo de cada linha):
--
-- insert into public.configuracoes (chave, valor) values
--   ('telegram_token', 'COLE-AQUI-O-TOKEN-DO-BOTFATHER'),
--   ('telegram_bot',   'NomeDoSeuRoboBot')
-- on conflict (chave) do update set valor = excluded.valor;
-- ===================================================================================

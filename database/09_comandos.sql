-- DoseCerta · 09 · Comandos do robô no Telegram: /hoje, /compras e /ajuda
-- Rode DEPOIS dos arquivos 01 a 08. Pode rodar de novo sem perder dados.
-- Atenção: se um dia rodar o 05_telegram.sql de novo, rode este arquivo logo depois.
--
--   /hoje          doses de hoje: tomadas, pendentes e atrasadas
--   /compras       lista de compras para 30 dias (ou /compras 15, /compras 60...)
--   /ajuda         lista os comandos
-- Funciona para o paciente e para o cuidador conectados ao robô.

-- Data e hora "agora" no fuso do paciente
create or replace function public.tg_agora()
returns timestamp
language sql stable
set search_path = public
as $$
  select now() at time zone coalesce((select valor from configuracoes where chave = 'fuso'), 'America/Sao_Paulo')
$$;

-- Texto da lista de compras de uma conta (mesma regra da tela Estoque do app)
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
                   m.estoque / (m.qtd_por_dose * cardinality(m.horarios)) as dias_estoque,
                   least(p_dias, coalesce(m.ate - v_hoje + 1, p_dias)) * m.qtd_por_dose * cardinality(m.horarios)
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

-- Texto das doses de hoje de uma conta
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
    select m.nome, m.dose, h.horario, d.tomado_em,
           split_part(h.horario, ':', 1)::int * 60 + split_part(h.horario, ':', 2)::int as minuto
      from medicamentos m
      cross join lateral unnest(m.horarios) as h(horario)
      left join doses_tomadas d
        on d.medicamento_id = m.id and d.data = v_hoje and d.horario = h.horario
     where m.usuario_id = p_uid and m.ativo and m.desde <= v_hoje and (m.ate is null or m.ate >= v_hoje)
     order by h.horario, m.nome
  loop
    v_total := v_total + 1;
    if r.tomado_em is not null then
      v_feitas := v_feitas + 1;
      v_txt := v_txt || '✅ ' || r.horario || '  ' || trim(r.nome || ' ' || r.dose) ||
               ' · tomado às ' || to_char(r.tomado_em at time zone v_fuso, 'HH24:MI') || chr(10);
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

-- Responde a um comando de texto. Devolve false se não for um comando conhecido.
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
      '/parar · desligar as mensagens');
    return true;
  end if;
  if v_cmd not in ('/hoje', '/compras') then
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
  loop
    v_achou := true;
    perform tg_enviar(p_chat, case v_cmd when '/hoje' then tg_texto_hoje(r.usuario_id)
                                         else tg_texto_compras(r.usuario_id, v_dias) end);
  end loop;

  if not v_achou then
    perform tg_enviar(p_chat, 'Este Telegram não está conectado a nenhuma conta do DoseCerta. ' ||
      'No app, abra a tela Rede e toque em "Conectar meu Telegram".');
  end if;
  return true;
end;
$$;

-- Mesmo tratamento do arquivo 05, agora com os comandos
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
        'Comandos: /hoje, /compras, /ajuda e /parar.');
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

-- Só o servidor usa estas funções
revoke execute on function public.tg_agora() from public, anon, authenticated;
revoke execute on function public.tg_texto_compras(uuid, int) from public, anon, authenticated;
revoke execute on function public.tg_texto_hoje(uuid) from public, anon, authenticated;
revoke execute on function public.tg_comando(bigint, text) from public, anon, authenticated;
revoke execute on function public.telegram_processar(jsonb) from public, anon, authenticated;

-- Mostra os comandos no menu "/" do Telegram
select public.tg_chamar('setMyCommands', jsonb_build_object('commands', jsonb_build_array(
  jsonb_build_object('command', 'hoje',    'description', 'Doses de hoje'),
  jsonb_build_object('command', 'compras', 'description', 'Lista de compras (30 dias)'),
  jsonb_build_object('command', 'ajuda',   'description', 'Ver os comandos'),
  jsonb_build_object('command', 'parar',   'description', 'Desligar as mensagens')
)));

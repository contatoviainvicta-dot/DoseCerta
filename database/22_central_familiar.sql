-- DoseCerta · 22 · Central 3.0 — Fase 2: convites com papel, cancelamento,
-- permissões escolhidas pelo paciente e histórico de acessos
-- Rode DEPOIS do arquivo 21. Pode rodar de novo sem perder dados.
-- Só ACRESCENTA colunas e funções; nada é apagado.

-- ---------------------------------------------------------------------------
-- 1. Convites: papel de quem vai entrar, quem criou, cancelamento e quem aceitou
-- ---------------------------------------------------------------------------
alter table public.convites add column if not exists papel        text not null default 'familiar';
alter table public.convites add column if not exists criado_por   uuid references public.usuarios (id) on delete set null;
alter table public.convites add column if not exists cancelado_em timestamptz;
alter table public.convites add column if not exists aceito_por   uuid references public.usuarios (id) on delete set null;
do $$ begin
  alter table public.convites add constraint convites_papel_valido check (papel in ('familiar','cuidador'));
exception when duplicate_object then null; end $$;

-- ---------------------------------------------------------------------------
-- 2. Permissões: quem alterou por último e se o paciente personalizou
--    (permissão personalizada vale sempre, mesmo no modo "observar")
-- ---------------------------------------------------------------------------
alter table public.permissoes_paciente add column if not exists personalizado  boolean not null default false;
alter table public.permissoes_paciente add column if not exists atualizado_em  timestamptz;
alter table public.permissoes_paciente add column if not exists atualizado_por uuid references public.usuarios (id) on delete set null;

-- ---------------------------------------------------------------------------
-- 3. Aceitar convite (mesmo nome e parâmetros de antes): agora respeita o
--    cancelamento e aplica o papel escolhido pelo paciente
-- ---------------------------------------------------------------------------
create or replace function public.aceitar_convite(p_codigo_hash text, p_cuidador uuid)
returns uuid
language plpgsql
set search_path = public
as $$
declare
  v_paciente uuid;
  v_papel    text;
begin
  update convites
     set usado_em = now(), aceito_por = p_cuidador
   where codigo_hash = p_codigo_hash and usado_em is null and cancelado_em is null and expira_em > now()
     and paciente_id <> p_cuidador
  returning paciente_id, papel into v_paciente, v_papel;
  if v_paciente is null then
    return null;
  end if;
  insert into acessos (paciente_id, cuidador_id) values (v_paciente, p_cuidador)
  on conflict do nothing;
  -- o gatilho do arquivo 21 cria a permissão como "familiar"; aqui vale o papel do convite
  update permissoes_paciente
     set papel = v_papel, permissoes = permissoes_padrao(v_papel), personalizado = (v_papel <> 'familiar'),
         atualizado_em = now(), atualizado_por = v_paciente
   where paciente_id = v_paciente and ator_id = p_cuidador and status = 'ativo';
  return v_paciente;
end;
$$;

-- ---------------------------------------------------------------------------
-- 4. Histórico de acessos de um paciente (ativos e revogados), com nomes
-- ---------------------------------------------------------------------------
create or replace function public.historico_acessos(p_paciente uuid)
returns table (ator_id uuid, email text, nome text, papel text, status text, origem text,
               concedido_em timestamptz, revogado_em timestamptz, revogado_por_nome text)
language sql stable
set search_path = public
as $$
  select p.ator_id, u.email, coalesce(pf.nome, ''), p.papel, p.status, p.origem, p.concedido_em, p.revogado_em,
         case when p.revogado_por is null then null
              when p.revogado_por = p.paciente_id then 'paciente'
              when p.revogado_por = p.ator_id then 'a própria pessoa'
              else 'outra pessoa' end
    from permissoes_paciente p
    join usuarios u on u.id = p.ator_id
    left join perfis pf on pf.usuario_id = p.ator_id
   where p.paciente_id = p_paciente
   order by coalesce(p.revogado_em, p.concedido_em) desc
   limit 50
$$;

-- ---------------------------------------------------------------------------
-- 5. Proteção igual às demais funções (só o servidor do app executa)
-- ---------------------------------------------------------------------------
revoke execute on function public.aceitar_convite(text, uuid) from public, anon, authenticated;
revoke execute on function public.historico_acessos(uuid) from public, anon, authenticated;
grant execute on function public.aceitar_convite(text, uuid) to service_role;
grant execute on function public.historico_acessos(uuid) to service_role;

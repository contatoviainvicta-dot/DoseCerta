-- DoseCerta · 30 · Central institucional — histórico de atribuições e trava contra atribuição duplicada
-- Rode DEPOIS do arquivo 29. Pode rodar de novo. NÃO apaga nada.
--   1. função de leitura do histórico (só administrador);
--   2. trava no banco: o mesmo paciente não fica atribuído duas vezes à mesma equipe/pessoa, nem se dois
--      cliques chegarem ao mesmo tempo (o segundo é simplesmente ignorado).
--
-- Só o administrador da instituição consegue chamar (a função confere, como o painel do arquivo 23).
-- Mostra quem foi atribuído a quem, quando e por quem; e quando foi retirado. Nenhum dado de saúde.

create or replace function public.org_historico_atribuicoes(p_ator uuid, p_org uuid, p_limite int default 60)
returns jsonb language plpgsql stable set search_path = public as $$
begin
  perform org_exigir_admin(p_ator, p_org);
  return coalesce((
    select jsonb_agg(jsonb_build_object(
             'quando', x.quando, 'acao', x.acao, 'paciente_id', x.paciente_id,
             'paciente', org_nome_pessoa(x.paciente_id), 'alvo', x.alvo,
             'por', case when x.por is null then null else org_nome_pessoa(x.por) end)
           order by x.quando desc)
      from (select * from (
              select t.criado_em as quando, 'atribuida' as acao, t.paciente_id,
                     case when t.equipe_id is not null then 'Equipe ' || coalesce(e.nome, '?')
                          else org_nome_pessoa(t.membro_id) end as alvo,
                     t.criado_por as por
                from atribuicoes_paciente t left join equipes e on e.id = t.equipe_id
               where t.organizacao_id = p_org
              union all
              select t.removido_em, 'retirada', t.paciente_id,
                     case when t.equipe_id is not null then 'Equipe ' || coalesce(e.nome, '?')
                          else org_nome_pessoa(t.membro_id) end,
                     (select a.ator_id from auditoria_acessos a
                       where a.organizacao_id = p_org and a.paciente_id = t.paciente_id
                         and a.acao = 'atribuicao_removida'
                         and a.quando between t.removido_em - interval '1 minute' and t.removido_em + interval '1 minute'
                       order by abs(extract(epoch from a.quando - t.removido_em)) limit 1)
                from atribuicoes_paciente t left join equipes e on e.id = t.equipe_id
               where t.organizacao_id = p_org and t.removido_em is not null) h
             order by h.quando desc
             limit greatest(1, least(coalesce(p_limite, 60), 500))) x), '[]'::jsonb);
end;
$$;

revoke execute on function public.org_historico_atribuicoes(uuid, uuid, int) from public, anon, authenticated;
grant execute on function public.org_historico_atribuicoes(uuid, uuid, int) to service_role;

-- 2. trava contra atribuição duplicada. Se já existir duplicada (antiga), a trava não é criada e aparece
--    um aviso: retire a repetida no painel e rode este arquivo de novo.
do $$
begin
  if exists (select 1 from atribuicoes_paciente where status = 'ativa'
              group by organizacao_id, paciente_id, coalesce(equipe_id, membro_id) having count(*) > 1) then
    raise notice 'Há atribuições repetidas: retire a repetida no painel e rode este arquivo de novo.';
  else
    create unique index if not exists atribuicoes_paciente_unica
      on public.atribuicoes_paciente (organizacao_id, paciente_id, coalesce(equipe_id, membro_id))
      where status = 'ativa';
  end if;
end $$;

-- mesma função do arquivo 23; muda só o "on conflict do nothing" (o clique repetido é ignorado)
create or replace function public.org_atribuir(p_ator uuid, p_org uuid, p_paciente uuid, p_equipe uuid, p_membro uuid)
returns void language plpgsql set search_path = public as $$
begin
  perform org_exigir_admin(p_ator, p_org);
  if not exists (select 1 from autorizacoes_institucionais where organizacao_id = p_org and paciente_id = p_paciente
                  and status <> 'desvinculada') then
    raise exception 'Este paciente não está vinculado à instituição.';
  end if;
  if (p_equipe is null) = (p_membro is null) then
    raise exception 'Escolha uma equipe ou um membro.';
  end if;
  if p_equipe is not null and not exists (select 1 from equipes where id = p_equipe and organizacao_id = p_org and ativa) then
    raise exception 'Equipe não encontrada.';
  end if;
  if p_membro is not null and not exists (select 1 from organizacao_membros where organizacao_id = p_org
                                           and usuario_id = p_membro and status = 'ativo') then
    raise exception 'Essa pessoa não é membro da instituição.';
  end if;
  insert into atribuicoes_paciente (organizacao_id, paciente_id, equipe_id, membro_id, criado_por)
  select p_org, p_paciente, p_equipe, p_membro, p_ator
   where not exists (select 1 from atribuicoes_paciente where organizacao_id = p_org and paciente_id = p_paciente
                      and status = 'ativa' and equipe_id is not distinct from p_equipe
                      and membro_id is not distinct from p_membro)
  on conflict do nothing;
  perform org_auditar(p_ator, p_org, p_paciente, 'paciente_atribuido');
end;
$$;
revoke execute on function public.org_atribuir(uuid, uuid, uuid, uuid, uuid) from public, anon, authenticated;
grant execute on function public.org_atribuir(uuid, uuid, uuid, uuid, uuid) to service_role;

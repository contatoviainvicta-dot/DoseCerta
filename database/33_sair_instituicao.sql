-- DoseCerta · 33 · "Sair da instituição" só para quem faz parte dela
-- Rode DEPOIS do arquivo 32. Pode rodar de novo. Para desfazer: 33_desfazer.sql.
--
-- Falha leve encontrada nos testes de autorização (Fase 3): chamando a função direto, quem NÃO era membro
-- conseguia "sair" de uma instituição. Ninguém era removido, mas ficava um registro falso ("membro
-- removido") na atividade daquela instituição. Agora a função recusa. O resto continua igual ao arquivo 23.

create or replace function public.org_remover_membro(p_ator uuid, p_org uuid, p_membro uuid)
returns void language plpgsql set search_path = public as $$
begin
  if p_ator is null or p_membro is null then
    raise exception 'Entre na sua conta de novo.';
  end if;
  if p_ator <> p_membro then
    perform org_exigir_admin(p_ator, p_org);
  elsif not exists (select 1 from organizacao_membros
                     where organizacao_id = p_org and usuario_id = p_membro and status = 'ativo') then
    raise exception 'Você não faz parte desta instituição.';
  end if;
  if not exists (select 1 from organizacao_membros
                  where organizacao_id = p_org and usuario_id = p_membro and status = 'ativo') then
    raise exception 'Essa pessoa não é membro da instituição.';
  end if;
  if exists (select 1 from organizacao_membros where organizacao_id = p_org and usuario_id = p_membro
              and status = 'ativo' and papel = 'admin_institucional')
     and (select count(*) from organizacao_membros where organizacao_id = p_org and status = 'ativo'
           and papel = 'admin_institucional') = 1 then
    raise exception 'A instituição precisa de pelo menos um administrador.';
  end if;
  update organizacao_membros set status = 'removido', removido_em = now(), removido_por = p_ator
   where organizacao_id = p_org and usuario_id = p_membro and status = 'ativo';
  update equipe_membros em set status = 'removido', removido_em = now()
    from equipes e
   where e.id = em.equipe_id and e.organizacao_id = p_org and em.usuario_id = p_membro and em.status = 'ativo';
  update atribuicoes_paciente set status = 'removida', removido_em = now()
   where organizacao_id = p_org and membro_id = p_membro and status = 'ativa';
  perform org_auditar(p_ator, p_org, null, 'membro_removido', jsonb_build_object('membro', p_membro));
end;
$$;
revoke execute on function public.org_remover_membro(uuid, uuid, uuid) from public, anon, authenticated;
grant execute on function public.org_remover_membro(uuid, uuid, uuid) to service_role;

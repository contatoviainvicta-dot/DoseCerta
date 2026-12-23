-- DoseCerta · 32 (desfazer) · Volta a criação de instituições ao jeito do arquivo 23
-- Só use se precisar voltar atrás. ATENÇÃO: depois disto, QUALQUER conta volta a poder criar instituição.
-- Rode também a versão anterior do código (sem services/plataforma.py), senão a tela da plataforma dá erro.
--
-- Não apaga nada: as tabelas administradores_plataforma, permissoes_plataforma e instituicoes_revisadas
-- ficam guardadas (sem efeito). Instituições desativadas pela plataforma continuam desativadas: para
-- reativar, rode antes: update public.organizacoes set ativa = true where id = '...';

create or replace function public.org_criar(p_ator uuid, p_nome text, p_tipo text)
returns uuid language plpgsql set search_path = public as $$
declare v_org uuid;
begin
  insert into organizacoes (nome, tipo, criado_por) values (trim(p_nome), p_tipo, p_ator) returning id into v_org;
  insert into organizacao_membros (organizacao_id, usuario_id, papel) values (v_org, p_ator, 'admin_institucional');
  perform org_auditar(p_ator, v_org, null, 'org_criada');
  return v_org;
end;
$$;
revoke execute on function public.org_criar(uuid, text, text) from public, anon, authenticated;
grant execute on function public.org_criar(uuid, text, text) to service_role;

drop function if exists public.plataforma_revisar_instituicao(uuid, uuid);
drop function if exists public.plataforma_ativar_instituicao(uuid, uuid, boolean);
drop function if exists public.plataforma_instituicoes(uuid);
drop function if exists public.plataforma_autorizados(uuid);
drop function if exists public.plataforma_revogar(uuid, uuid);
drop function if exists public.plataforma_conceder(uuid, text);
drop function if exists public.plataforma_exigir_admin(uuid);
drop function if exists public.pode_criar_instituicao(uuid);
drop function if exists public.plataforma_eh_admin(uuid);

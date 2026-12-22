-- DoseCerta · 26 · Auditoria da Central — teto de permissões por papel
-- Rode DEPOIS do arquivo 25. Pode rodar de novo. Não apaga nem altera nenhuma linha existente.
--
-- Regra: cuidador, supervisor e profissional de saúde nunca alteram a receita (gerenciar_medicamentos)
-- e ninguém além do próprio paciente gerencia cuidadores (gerenciar_cuidadores).
-- A trava vale para gravações NOVAS ("not valid" = não confere as linhas antigas). As antigas já são
-- limitadas pelo app (services/autorizador.py, TETO) e aparecem no arquivo 25_verificacao.sql para revisão.

do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'permissoes_teto_papel'
                  and conrelid = 'public.permissoes_paciente'::regclass) then
    alter table public.permissoes_paciente
      add constraint permissoes_teto_papel check (
        not ('gerenciar_cuidadores' = any (permissoes))
        and (papel = 'familiar' or not ('gerenciar_medicamentos' = any (permissoes)))
      ) not valid;
  end if;
end $$;

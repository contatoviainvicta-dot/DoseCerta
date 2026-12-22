-- DoseCerta · 27 · Auditoria da Central — revisão dos vínculos antigos
-- Rode DEPOIS do arquivo 26. Pode rodar de novo. Só ACRESCENTA (duas colunas e três funções).
--
-- "Precisa de revisão" = vínculo ativo cujas permissões o paciente NUNCA escolheu:
--   os migrados no arquivo 21 e os criados antes do convite com papel (arquivo 22).
--   (personalizado = false, atualizado_por vazio e ainda não revisado.)
-- Ao revisar, o paciente confirma ou ajusta. Depois disso as permissões daquela pessoa valem sempre,
-- mesmo no modo "observar" — é a passagem segura para o bloqueio, uma pessoa por vez.

alter table public.permissoes_paciente add column if not exists revisado_em  timestamptz;
alter table public.permissoes_paciente add column if not exists revisado_por uuid references public.usuarios (id) on delete set null;

create or replace function public.vinculo_precisa_revisao(p public.permissoes_paciente)
returns boolean language sql immutable set search_path = public as $$
  select p.status = 'ativo' and not p.personalizado and p.atualizado_por is null and p.revisado_em is null
$$;

-- vínculos do paciente que ainda precisam de revisão, com o que cada pessoa tentou além do permitido
create or replace function public.revisao_vinculos(p_paciente uuid)
returns table (ator_id uuid, nome text, email text, papel text, permissoes text[], origem text,
               concedido_em timestamptz, fora_do_permitido bigint)
language sql stable set search_path = public as $$
  select p.ator_id, coalesce(pf.nome, ''), u.email, p.papel, p.permissoes, p.origem, p.concedido_em,
         (select count(*) from auditoria_acessos a
           where a.paciente_id = p.paciente_id and a.ator_id = p.ator_id and a.resultado = 'observado'
             and a.quando > now() - interval '30 days')
    from permissoes_paciente p
    join usuarios u on u.id = p.ator_id
    left join perfis pf on pf.usuario_id = p.ator_id
   where p.paciente_id = p_paciente and vinculo_precisa_revisao(p)
   order by p.concedido_em
$$;

-- o paciente confirma as permissões como estão (passam a valer sempre, mesmo no modo observar)
create or replace function public.confirmar_vinculo(p_paciente uuid, p_ator uuid)
returns boolean language plpgsql set search_path = public as $$
begin
  update permissoes_paciente
     set revisado_em = now(), revisado_por = p_paciente, personalizado = true,
         atualizado_em = now(), atualizado_por = p_paciente
   where paciente_id = p_paciente and ator_id = p_ator and status = 'ativo';
  if not found then
    return false;
  end if;
  insert into auditoria_acessos (ator_id, paciente_id, acao, resultado, detalhes)
  values (p_paciente, p_paciente, 'permissoes_confirmadas', 'permitido', jsonb_build_object('para', p_ator));
  return true;
end;
$$;

do $$
declare f text;
begin
  foreach f in array array['vinculo_precisa_revisao(public.permissoes_paciente)', 'revisao_vinculos(uuid)',
                           'confirmar_vinculo(uuid,uuid)'] loop
    execute format('revoke execute on function public.%s from public, anon, authenticated', f);
    execute format('grant execute on function public.%s to service_role', f);
  end loop;
end $$;

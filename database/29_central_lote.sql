-- DoseCerta · 29 · Central de cuidados em lote
-- Rode DEPOIS do arquivo 28. Pode rodar de novo. Só ACRESCENTA uma função de leitura (não grava nada).
--
-- Antes, a Central fazia umas 10 consultas POR paciente. Com esta função, os dados de todos os
-- pacientes da tela vêm numa consulta só. As permissões continuam sendo conferidas uma a uma pelo
-- app (o mesmo autorizador de sempre). A função ainda confere, por conta própria, que quem pede
-- tem vínculo ativo (ou acesso institucional) com cada paciente: os outros nem voltam.
-- Sem este arquivo, a Central continua funcionando do jeito antigo (mais lenta).

create or replace function public.central_lote(p_ator uuid, p_pacientes uuid[], p_desde date, p_dia date,
                                               p_sinais_desde timestamptz, p_aplic_desde timestamptz)
returns table (paciente_id uuid, dados jsonb)
language sql stable set search_path = public as $$
  select u.id, jsonb_build_object(
    'perfil',       (select to_jsonb(pf) from perfis pf where pf.usuario_id = u.id),
    'medicamentos', coalesce((select jsonb_agg(to_jsonb(m) order by m.nome) from medicamentos m
                               where m.usuario_id = u.id and m.ativo and (m.ate is null or m.ate >= p_desde)), '[]'),
    'doses',        coalesce((select jsonb_agg(to_jsonb(d)) from doses_tomadas d
                               where d.usuario_id = u.id and d.data between p_desde and p_dia), '[]'),
    'recusas',      coalesce((select jsonb_agg(to_jsonb(r)) from doses_recusadas r
                               where r.usuario_id = u.id and r.data between p_desde and p_dia), '[]'),
    'sinais',       coalesce((select jsonb_agg(to_jsonb(s) order by s.medido_em desc) from sinais_vitais s
                               where s.usuario_id = u.id and s.medido_em >= p_sinais_desde), '[]'),
    'consultas',    coalesce((select jsonb_agg(to_jsonb(c) order by c.data, c.hora nulls last) from consultas c
                               where c.usuario_id = u.id and c.data >= p_dia), '[]'),
    'aplicacoes',   coalesce((select jsonb_agg(to_jsonb(a) order by a.aplicado_em desc) from (
                                select * from aplicacoes a0 where a0.usuario_id = u.id and a0.aplicado_em >= p_aplic_desde
                                 order by a0.aplicado_em desc limit 500) a), '[]'),
    'conferencias', coalesce((select jsonb_agg(to_jsonb(k)) from seguranca_conferencias k
                               where k.usuario_id = u.id), '[]'),
    -- último registro (dose, recusa, sinal ou sintoma) e quem fez: "última atualização"
    'ultimo',       (select jsonb_build_object('quando', x.quando, 'por', x.por, 'tipo', x.tipo,
                                               'por_nome', coalesce(nullif(pp.nome, ''), uu.email))
                       from (select * from (select d.tomado_em as quando, d.registrado_por as por, 'dose' as tipo
                                              from doses_tomadas d where d.usuario_id = u.id and d.tomado_em is not null
                                             order by d.tomado_em desc limit 1) a
                             union all
                             select * from (select r.registrado_em, r.registrado_por, 'recusa' from doses_recusadas r
                                             where r.usuario_id = u.id and r.registrado_em is not null
                                             order by r.registrado_em desc limit 1) b
                             union all
                             select * from (select s.medido_em, s.registrado_por, 'sinal' from sinais_vitais s
                                             where s.usuario_id = u.id order by s.medido_em desc limit 1) c
                             union all
                             select * from (select t.registrado_em, t.registrado_por, 'sintoma' from sintomas t
                                             where t.usuario_id = u.id and t.registrado_em is not null
                                             order by t.registrado_em desc limit 1) e) x
                       left join usuarios uu on uu.id = x.por
                       left join perfis pp on pp.usuario_id = x.por
                      order by x.quando desc limit 1))
    from usuarios u
   where u.id = any(p_pacientes)
     and (u.id = p_ator
          or exists (select 1 from permissoes_paciente p
                      where p.paciente_id = u.id and p.ator_id = p_ator and p.status = 'ativo')
          or exists (select 1 from acesso_institucional(u.id, p_ator)))
$$;

revoke execute on function public.central_lote(uuid, uuid[], date, date, timestamptz, timestamptz)
  from public, anon, authenticated;
grant execute on function public.central_lote(uuid, uuid[], date, date, timestamptz, timestamptz) to service_role;

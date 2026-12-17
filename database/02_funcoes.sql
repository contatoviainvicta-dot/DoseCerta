-- DoseCerta · 02 · Funções
-- Marcar e desmarcar uma dose ajustam o estoque na mesma operação (sem risco de contar duas vezes).

create or replace function public.marcar_dose(
  p_medicamento uuid, p_data date, p_horario text, p_tomado_em timestamptz default now()
) returns void
language plpgsql
set search_path = public
as $$
begin
  insert into doses_tomadas (medicamento_id, data, horario, tomado_em)
  values (p_medicamento, p_data, p_horario, coalesce(p_tomado_em, now()))
  on conflict (medicamento_id, data, horario) do nothing;

  if found then
    update medicamentos
       set estoque = greatest(estoque - qtd_por_dose, 0)
     where id = p_medicamento;
  end if;
end;
$$;

create or replace function public.desmarcar_dose(
  p_medicamento uuid, p_data date, p_horario text
) returns void
language plpgsql
set search_path = public
as $$
begin
  delete from doses_tomadas
   where medicamento_id = p_medicamento and data = p_data and horario = p_horario;

  if found then
    update medicamentos
       set estoque = estoque + qtd_por_dose
     where id = p_medicamento;
  end if;
end;
$$;

create or replace function public.repor_estoque(p_medicamento uuid, p_quantidade integer)
returns void
language sql
set search_path = public
as $$
  update medicamentos set estoque = estoque + greatest(p_quantidade, 0) where id = p_medicamento;
$$;

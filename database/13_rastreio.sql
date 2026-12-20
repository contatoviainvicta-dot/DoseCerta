-- DoseCerta · 13 · Quem registrou cada dose e cada medida (rastreabilidade do relatório)
-- Rode DEPOIS dos arquivos 01 a 12. Pode rodar de novo sem perder dados.
-- Atenção: se um dia rodar o 04_contas.sql de novo, rode este arquivo logo depois.
--
-- Cada dose marcada e cada medida guardam quem registrou (a própria pessoa ou um cuidador
-- da conta compartilhada) e por onde (app ou Telegram). Registros antigos ficam "sem informação".

alter table public.doses_tomadas add column if not exists registrado_por  uuid references public.usuarios (id) on delete set null;
alter table public.doses_tomadas add column if not exists registrado_via  text check (registrado_via in ('app', 'telegram'));
alter table public.sinais_vitais add column if not exists registrado_por  uuid references public.usuarios (id) on delete set null;
alter table public.sinais_vitais add column if not exists registrado_via  text check (registrado_via in ('app', 'telegram'));

-- Marcar dose: agora com quem registrou.
-- O app sempre informa p_por; o botão "Tomei" do Telegram não informa (é a própria pessoa).
drop function if exists public.marcar_dose(uuid, uuid, date, text, timestamptz);
create or replace function public.marcar_dose(
  p_usuario uuid, p_medicamento uuid, p_data date, p_horario text,
  p_tomado_em timestamptz default now(), p_por uuid default null
) returns void
language plpgsql
set search_path = public
as $$
begin
  if not exists (select 1 from medicamentos where id = p_medicamento and usuario_id = p_usuario) then
    return;
  end if;

  insert into doses_tomadas (usuario_id, medicamento_id, data, horario, tomado_em, registrado_por, registrado_via)
  values (p_usuario, p_medicamento, p_data, p_horario, coalesce(p_tomado_em, now()),
          coalesce(p_por, p_usuario), case when p_por is null then 'telegram' else 'app' end)
  on conflict (medicamento_id, data, horario) do nothing;

  if found then
    update medicamentos
       set estoque = greatest(estoque - qtd_por_dose, 0)
     where id = p_medicamento;
  end if;
end;
$$;

revoke execute on function public.marcar_dose(uuid, uuid, date, text, timestamptz, uuid) from public, anon, authenticated;

-- DoseCerta · 03 · Segurança
-- Liga o RLS sem nenhuma política: a chave pública (anon) não lê nem grava nada.
-- Só o app no Streamlit, com a chave service_role guardada nos Secrets, acessa os dados.

alter table public.perfil         enable row level security;
alter table public.medicamentos   enable row level security;
alter table public.doses_tomadas  enable row level security;
alter table public.sinais_vitais  enable row level security;

revoke execute on function public.marcar_dose(uuid, date, text, timestamptz) from public, anon, authenticated;
revoke execute on function public.desmarcar_dose(uuid, date, text)          from public, anon, authenticated;
revoke execute on function public.repor_estoque(uuid, integer)              from public, anon, authenticated;
grant  execute on function public.marcar_dose(uuid, date, text, timestamptz) to service_role;
grant  execute on function public.desmarcar_dose(uuid, date, text)          to service_role;
grant  execute on function public.repor_estoque(uuid, integer)              to service_role;

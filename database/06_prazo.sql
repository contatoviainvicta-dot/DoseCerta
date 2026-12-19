-- DoseCerta · 06 · Remédio com prazo (ex.: antibiótico por 7 dias)
-- Rode DEPOIS dos arquivos 01 a 05. Pode rodar de novo sem perder dados.
-- "ate" é o último dia do tratamento; vazio = uso contínuo.
-- Depois do último dia o remédio some da rotina e do Telegram, mas o histórico continua guardado.

alter table public.medicamentos add column if not exists ate date;

do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'medicamentos_ate_check') then
    alter table public.medicamentos
      add constraint medicamentos_ate_check check (ate is null or ate >= desde);
  end if;
end $$;

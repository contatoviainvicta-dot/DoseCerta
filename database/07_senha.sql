-- DoseCerta · 07 · Trocar e recuperar senha
-- Rode DEPOIS dos arquivos 01 a 06. Pode rodar de novo sem perder dados.
--
-- "Esqueci minha senha": o app manda um código de 6 números pelo Telegram da conta.
-- Quem não tem Telegram: o responsável pelo app gera um código aqui no SQL Editor
-- e passa para a pessoa (veja o final do arquivo).

alter table public.usuarios add column if not exists codigo_hash       text;
alter table public.usuarios add column if not exists codigo_expira     timestamptz;
alter table public.usuarios add column if not exists codigo_tentativas smallint not null default 0;

-- Gera um código de recuperação válido por 24 horas e mostra na tela (só para o responsável)
create or replace function public.liberar_nova_senha(p_email text)
returns text
language plpgsql
set search_path = public
as $$
declare
  v_codigo text := lpad((floor(random() * 1000000))::int::text, 6, '0');
begin
  update usuarios
     set codigo_hash = 'sha256$' || encode(sha256(convert_to(v_codigo, 'UTF8')), 'hex'),
         codigo_expira = now() + interval '24 hours',
         codigo_tentativas = 0
   where email = lower(trim(p_email));
  if not found then
    return 'Não existe conta com este e-mail.';
  end if;
  return 'Código para ' || lower(trim(p_email)) || ': ' || v_codigo ||
         '  (vale 24 horas; no app: Entrar › Esqueci minha senha › Já tenho um código)';
end;
$$;

revoke execute on function public.liberar_nova_senha(text) from public, anon, authenticated;

-- ===================================================================================
-- Para gerar um código para alguém sem Telegram, rode só a linha abaixo
-- (tire os dois traços e troque o e-mail):
--
-- select public.liberar_nova_senha('email.da.pessoa@gmail.com');
-- ===================================================================================

-- DoseCerta · 28 · Fecha o acesso público que a verificação (arquivo 25) apontou
-- Pode rodar de novo. NÃO apaga nada e NÃO mexe nos dados.
--
-- Por que aparece: o Supabase dá, por padrão, permissão de tabela às chaves "anon" e "authenticated".
-- O app não usa essas chaves (só o servidor, com a service_role). Hoje o RLS ligado e sem políticas já
-- impede essas chaves de lerem qualquer linha; aqui tiramos também a permissão em si (segunda tranca).
-- A service_role (usada pelo app) não é afetada.

-- 1. tabelas e sequências que já existem
revoke all on all tables    in schema public from anon, authenticated;
revoke all on all sequences in schema public from anon, authenticated;

-- 2. tabelas criadas daqui para frente já nascem fechadas
alter default privileges in schema public revoke all on tables    from anon, authenticated;
alter default privileges in schema public revoke all on sequences from anon, authenticated;

-- 3. função auxiliar do arquivo 12 (só monta o texto do lembrete de água; não lê dados)
revoke execute on function public.tg_texto_agua(int, int) from public, anon, authenticated;
grant  execute on function public.tg_texto_agua(int, int) to service_role;

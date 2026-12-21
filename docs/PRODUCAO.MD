# DoseCerta 3.0 — Preparação para produção

Lista de conferência para colocar e manter a Central Multipaciente no ar com segurança.
Nada aqui troca o login, o Streamlit, o Python ou o Supabase.

## 1. Ordem de instalação

1. **Supabase › SQL Editor:** rode, em ordem, os arquivos `database/21` a `database/24` que ainda não rodou.
   Todos só acrescentam e podem ser rodados de novo sem perder dados.
2. **GitHub:** envie os arquivos do pacote da fase.
3. **Streamlit Cloud:** Manage app › ⋮ › **Reboot app**. Sem isso, o servidor continua com o código antigo na memória.
4. **Supabase › SQL Editor:** rode `database/25_verificacao.sql`. Ele só lê. Tudo deve aparecer **OK**,
   menos "Modo da autorização" enquanto o bloqueio não for ligado (passo 3 abaixo).

## 2. Segredos (nunca no GitHub)

| Segredo | Onde fica | Observação |
|---|---|---|
| `SUPABASE_URL`, `SUPABASE_KEY` (service_role) | Streamlit Cloud › Settings › **Secrets** | A chave service_role passa por cima do RLS: só o servidor do app pode tê-la. |
| Token do robô do Telegram | Tabela `configuracoes` no Supabase | Não aparece no código. |
| `.streamlit/secrets.toml` | Só no computador de quem desenvolve | Nunca enviar ao GitHub. |

O teste `test_nenhum_segredo_no_repositorio` procura chaves do Supabase e tokens do Telegram em todos os arquivos.

## 3. Ligar o bloqueio (modo "bloquear")

Hoje a autorização está no modo **observar** para familiares antigos: quando falta permissão, a ação passa,
mas fica registrada como "observado". (Permissões escolhidas pelo paciente e acessos por instituição
já bloqueiam sempre.)

1. Rode `database/25_verificacao.sql` e veja, na linha "Modo da autorização", quantas
   **tentativas sem permissão** houve nos últimos 7 dias.
2. Se for **0** (ou se forem testes seus), ligue o bloqueio:

   ```sql
   update public.configuracoes set valor = 'bloquear' where chave = 'autorizacao_modo';
   ```

3. Para voltar atrás, se algum familiar perder um acesso que deveria ter:

   ```sql
   update public.configuracoes set valor = 'observar' where chave = 'autorizacao_modo';
   ```

   Vale na próxima tela aberta; não precisa de Reboot.

## 4. Volta para a versão anterior (rollback)

- **Código:** cada fase tem uma marca no Git (`v2-estavel`, `fase-1` … `fase-5`). Para voltar, envie de novo ao
  GitHub os arquivos do pacote da fase anterior e faça Reboot.
- **Banco:** os arquivos 21 a 24 só acrescentam tabelas e funções. O código antigo ignora o que não usa,
  então não é preciso apagar nada para voltar. **Não apague tabelas**: a auditoria e o histórico se perderiam.

## 5. Proteções que existem hoje

| Camada | O que faz |
|---|---|
| Login próprio (scrypt) | Senha guardada só como resumo; sessão de 30 dias guardada como resumo. |
| Limite de tentativas | 5 senhas erradas seguidas bloqueiam o e-mail por 15 minutos (mesma mensagem com ou sem conta). |
| Autorizador no servidor | Toda leitura e gravação passa por `RepoProtegido`: confere o vínculo no banco, nega por padrão e registra as negativas. |
| Funções do banco | Regras de instituição (administrador, atribuição, autorização do paciente) conferidas dentro do Postgres. |
| RLS ligado, sem políticas | O público (chave anon) não lê nada. Só o servidor do app acessa. |
| Auditoria só de inclusão | `auditoria_acessos` não aceita alterar nem apagar. Não guarda valores de saúde. |

## 6. Manutenção

- **Uma vez por mês:** rode `25_verificacao.sql`.
- **Quando alguém relatar acesso estranho:** a própria pessoa vê em Rede › Sua conta › *Atividade de outras pessoas na sua conta*.
  O administrador vê em Painel da instituição › *Atividade da instituição*.
- **Crescimento da auditoria:** cada linha é pequena (sem dados de saúde). Com milhares de usuários, avalie
  guardar as linhas com mais de 2 anos numa tabela de arquivo, em vez de apagar.
- **LGPD:** os relatórios são "documento de dados registrados", sem interpretação médica. A auditoria guarda
  quem, quando e o quê, nunca o valor medido.

## 7. Testes

- **No computador de desenvolvimento:** `python -m pytest tests -q` roda os testes no modo memória.
- **Com um banco de teste:** defina `DOSECERTA_TESTE_POSTGREST` com o endereço de um banco de teste e rode de novo.
  Isso inclui os testes de instituição e de banco. **Nunca aponte os testes para o banco de produção**: eles criam contas de teste.

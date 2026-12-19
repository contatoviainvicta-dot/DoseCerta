# DoseCerta

Gestão de medicamentos para pacientes crônicos e cuidadores.
**Streamlit** (app) + **Supabase** (banco) + **GitHub** (código).

## Estrutura

```
dosecerta/
├── app.py                      # ponto de entrada: login, navegação inferior, roteamento
├── requirements.txt            # dependências Python
├── .gitignore                  # impede enviar segredos ao GitHub
├── .streamlit/
│   ├── config.toml             # tema do Streamlit
│   └── secrets.toml.example    # modelo dos segredos (o real NÃO vai para o GitHub)
├── database/                   # rodar no Supabase, nesta ordem
│   ├── 01_schema.sql           # tabelas
│   ├── 02_funcoes.sql          # marcar/desmarcar dose e repor estoque (atômico)
│   ├── 03_seguranca.sql        # RLS: só o app acessa os dados
│   └── 04_contas.sql           # contas com e-mail e senha; cada conta vê só os seus dados
├── core/                       # base do sistema
│   ├── config.py               # constantes, paletas, metas, regras de alerta
│   ├── tempo.py                # datas e horas no fuso do paciente
│   └── modelos.py              # Perfil, Medicamento, Dose, SinalVital
├── data/                       # acesso a dados (camada de repositório)
│   ├── base.py                 # contrato (interface) dos repositórios
│   ├── supabase_repo.py        # implementação Supabase
│   ├── memoria_repo.py         # implementação em memória (modo demonstração)
│   └── fabrica.py              # escolhe Supabase ou memória
├── services/                   # regras de negócio (sem Streamlit)
│   ├── agenda.py               # doses do dia, turnos, status, atrasos
│   ├── estoque.py              # dias restantes e nível de alerta
│   ├── adesao.py               # adesão dos últimos 30 dias
│   ├── alertas.py              # links de WhatsApp e som do alarme
│   ├── autenticacao.py         # criar conta, entrar, senha com hash (scrypt)
│   ├── relatorio_pdf.py        # PDF para o médico
│   └── exemplo.py              # dados de exemplo
├── ui/                         # peças visuais
│   ├── estilo.py               # CSS (fonte grande, alto contraste)
│   ├── componentes.py          # selos, barras, avisos em HTML
│   ├── dialogos.py             # janelas: cadastrar remédio, cuidador
│   ├── sessao.py               # quem está logado; sair
│   └── vigia.py                # lembretes a cada minuto
└── views/                      # as telas
    ├── login.py                # entrar / criar conta
    ├── hoje.py
    ├── estoque.py
    ├── relatorios.py
    └── rede.py
```

Regra das camadas: `views` → `services` → `core`; só `data` conversa com o banco.

## 1. Supabase (banco)

1. Crie um projeto em supabase.com.
2. **SQL Editor › New query**: cole e rode `database/01_schema.sql`, depois `02_funcoes.sql`, `03_seguranca.sql` e `04_contas.sql`.
3. **Project Settings › API**: copie a **Project URL** e a chave **service_role** (ou a *secret key* `sb_secret_...`).
   Essa chave dá acesso total: ela fica só nos Secrets do Streamlit, nunca no GitHub.

## 2. GitHub (código)

Crie um repositório (pode ser privado) e envie todos os arquivos desta pasta mantendo as pastas.
Pelo site: **Add file › Upload files** e arraste o conteúdo da pasta.
**Não envie** um arquivo `.streamlit/secrets.toml`.

## 3. Streamlit Community Cloud (execução)

1. share.streamlit.io › **Create app** › escolha o repositório, branch `main`, arquivo `app.py`.
2. **Advanced settings**: escolha **Python 3.12** (o 3.14 não funciona com a biblioteca do Supabase) e, em **Secrets**, cole (com seus valores):

```toml
SUPABASE_URL = "https://SEU-PROJETO.supabase.co"
SUPABASE_KEY = "sua-chave-service-role"
FUSO_HORARIO = "America/Sao_Paulo"
```

3. **Deploy**. No celular, abra o endereço e use "Adicionar à tela inicial".

## Rodar no computador

```bash
pip install -r requirements.txt
streamlit run app.py
```

Sem `secrets.toml` o app abre em **modo demonstração** (dados só na memória).
Para usar o Supabase local, copie `.streamlit/secrets.toml.example` para `.streamlit/secrets.toml` e preencha.

## Limites

- Cada conta (e-mail e senha) tem seus próprios remédios e dados. Os dados criados antes do login ficam com a primeira conta.
- Não há "esqueci minha senha" por e-mail. Para trocar a senha de alguém, apague a linha da conta na tabela `usuarios` do Supabase e crie a conta de novo (isso apaga os dados dela).
- Ao atualizar a página (F5) ou fechar o navegador, é preciso entrar de novo.
- Lembretes e alarme tocam com o app aberto; o Streamlit não envia notificação com o app fechado.
- O aviso ao cuidador abre o WhatsApp com a mensagem pronta; o envio é manual.
- "Escanear receita" guarda a foto só como referência; a leitura automática não existe ainda.

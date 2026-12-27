# DFrezzingController

Aplicativo desktop para Windows empacotado com **Tauri v2** para controle unificado de aparelhos de ar-condicionado **Hisense** (via ConnectLife) e **Midea / SmartHome** (via nuvem MSmart + rede local LAN V3).

O projeto adota uma arquitetura **Local-First** baseada no padrão **Adapter**: o shell desktop inicia automaticamente o backend local em **Python (FastAPI)** na porta `8000` (`127.0.0.1`), traduzindo protocolos proprietários de cada fabricante para uma API REST padronizada consumida pela interface em **Vue 3 + TypeScript**.

---

## Funcionalidades do Aplicativo

* **Suporte Multi-Marca (Hisense e Midea):**
  * **Hisense (ConnectLife):** Autenticação por e-mail/senha, leitura de propriedades e envio de comandos via nuvem, com leitura de mapa de capacidades em `api-python/dump/` e renovação automática de sessão caso o token expire.
  * **Midea / SmartHome (MSmart V3):** Autenticação inicial na nuvem (`SmartHomeCloud` / `NetHomePlusCloud`) para extração de `token` e `key` criptográficos e descoberta via broadcast UDP (portas `6445` / `20086`), seguida de controle direto na rede local (TCP porta `6444`) com recuperação automática caso o roteador altere o IP via DHCP.
* **Leitura Dinâmica de Funções (Capabilities):** O backend identifica as funções suportadas pelo modelo conectado (`modes`, `fanSpeeds`, `swing`, `eco`, `sleep`) e a interface exibe e habilita apenas os controles compatíveis com o aparelho.
* **Controle Completo e Modos Nativos:**
  * Ligar e desligar o aparelho (`power`).
  * Termostato radial interativo (`16°C` a `30°C`) com ajuste por arraste no arco, botões `+`/`-`, paleta térmica dinâmica de 8 cores e alternância entre **°C** e **°F** sincronizada com o dispositivo e salva no navegador.
  * Seleção de modos nativos: **Refrigerar** (`cool`), **Aquecer** (`heat`), **Desumidificar** (`dry`), **Ventilar** (`fan`), **Automático** (`auto`) e **Eco** (`eco`).
  * Intensidade de ventilação: **Auto**, **Baixa**, **Média** e **Alta**.
  * Ações secundárias conforme capacidade do aparelho: **Oscilar** (`swing`) e **Dormir** (`sleep`).
  * Leitura do sensor de temperatura ambiente exibida no cabeçalho e na tela de diagnóstico.
* **Sincronização Otimista e Polling Inteligente:** Atualizações otimistas na UI com fila de envio sequencial, debounce para comandos rápidos no driver Hisense, janela de propagação para evitar oscilação visual durante sincronização e polling automático a cada 20 segundos apenas quando a janela está visível e em foco.
* **Persistência Segura de Sessão:** Credenciais e chaves da sessão ativa são armazenadas no **Cofre de Credenciais do Windows** (via `keyring`, serviço `DFrezzingController`), restaurando o aparelho automaticamente ao abrir o app sem exigir novo login.
* **Diagnóstico e Status em Tempo Real:** Tela dedicada (**Checar Status**) que testa a disponibilidade e latência (ms) da API local (`GET /health`) e da comunicação com o aparelho (`GET /ac/status`), exibindo a telemetria completa do dispositivo.
* **Verificação de Atualizações e Logout Seguro:** Botão **Find Update** no cabeçalho e modal de confirmação para desconectar o aparelho e limpar a sessão salva.
* **Empacotamento Desktop (Tauri v2 + NSIS):** Gerencia o processo filho do backend Python silenciosamente (`CREATE_NO_WINDOW`) durante a execução do app e encerra o processo automaticamente ao fechar a janela.

---

## Stack Tecnológica

| Camada | Diretório | Tecnologias | Responsabilidade |
| :--- | :--- | :--- | :--- |
| **Backend Local** | `api-python/` | Python 3.11+, FastAPI, Uvicorn, Pydantic, `connectlife`, `msmart-ng`, `keyring` | Drivers multi-marca (`BaseAcAdapter`), persistência no cofre do Windows, telemetria de tempos e API REST local. |
| **Frontend UI** | `frontend-vue/` | Vue 3, TypeScript, Vite, Tailwind CSS v4, Pinia, `lucide-vue-next` | Interface desktop, controle radial de temperatura, exibição dinâmica de capacidades e tela de diagnóstico. |
| **Shell Desktop** | `src-tauri/` | Tauri v2 (Rust), NSIS | Inicialização e encerramento do backend Python, janela desktop (`980x760`) e geração do instalador Windows. |
| **Reservado** | `backend-java/` | — | Diretório reservado para eventual migração futura de backend remoto. |

---

## Estrutura do Monorepo

```text
DFrezzingController/
├── api-python/             # API REST local e adaptadores Hisense / Midea
│   ├── adapters/           # BaseAcAdapter, HisenseAdapter e MideaAdapter
│   ├── config/             # Configurações (.env), logging e medição Server-Timing
│   ├── dump/               # Dumps de propriedades Hisense (ex.: 008-301.json)
│   ├── enums/              # Enums de domínio e mapeamentos de fabricante
│   ├── mappers/            # Conversão bidirecional Domínio <-> Fabricante
│   ├── schemas/            # Modelos Pydantic (AcStatus, AcCommand, LoginRequest, Sessões)
│   ├── main.py             # Rotas FastAPI, middlewares e ciclo de vida
│   └── session_store.py    # Persistência segura no Windows Credential Manager (keyring)
├── frontend-vue/           # Interface desktop (Vue 3 + TypeScript + Vite)
│   └── src/
│       ├── api/            # Clientes HTTP (authService, acService, updateService)
│       ├── components/     # Termostato radial, arco interativo e seletor de marca
│       ├── types/          # Contratos TypeScript e paleta térmica
│       └── views/          # LoginView, DashboardView e StatusCheckView
├── src-tauri/              # Configuração Tauri v2 (Rust) e empacotamento Windows (NSIS)
├── backend-java/           # Diretório reservado para evolução futura
├── CHANGELOG.md            # Histórico resumido de versões
└── README.md               # Documentação geral do projeto
```

---

## Contrato HTTP Padronizado

Todos os drivers expõem os mesmos endpoints em `http://127.0.0.1:8000`:

| Método | Rota | Descrição |
| :--- | :--- | :--- |
| `GET` | `/health` | Verifica se o backend está ativo, se há sessão carregada (`hasSession`) e qual a marca ativa (`brand`). |
| `POST` | `/auth/login` | Autentica na conta (`hisense` ou `midea`), descobre o dispositivo, salva a sessão no cofre do Windows e ativa o adapter. |
| `POST` | `/auth/logout` | Limpa a sessão no Windows Credential Manager e redefine o adapter em memória. |
| `GET` | `/ac/status` | Retorna o estado normalizado (`power`, `targetTemp`, `ambientTemp`, `mode`, `fanSpeed`, `swing`, `eco`, `sleep`, `tempUnit` e `capabilities`). Aceita `?force=true` para ignorar overrides pendentes. |
| `POST` | `/ac/command` | Aplica atualizações parciais de estado no aparelho ativo e retorna o `AcStatus` atualizado. |

---

## Executando em Desenvolvimento e Build

### Pré-requisitos
* **Python 3.11+**
* **Node.js 20+** e **npm**
* **Rust / Cargo** e **Tauri CLI** (apenas para rodar ou gerar o build desktop via Tauri)
* Conta configurada no **ConnectLife** (Hisense) ou **MSmartHome / NetHome Plus** (Midea) com o ar-condicionado já pareado na rede Wi-Fi.

### 1. Subir o Backend (`api-python`)
```powershell
cd api-python
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload
```
* **API Local:** `http://127.0.0.1:8000`
* **Swagger UI:** `http://127.0.0.1:8000/docs`

### 2. Subir o Frontend (`frontend-vue`)
Em outro terminal:
```powershell
cd frontend-vue
npm install
npm run dev
```
* **Interface Dev:** `http://localhost:5173`

### 3. Build Desktop com Tauri (`src-tauri`)
Na raiz do projeto (`DFrezzingController/`), certifique-se de que o ambiente `.venv` de `api-python/` esteja configurado e execute o comando Tauri correspondente:
```powershell
# Executar em modo desenvolvimento desktop
cargo tauri dev

# Gerar build e instalador Windows (NSIS)
cargo tauri build
```
O comando de build executa `npm --prefix frontend-vue run build`, compila o binário Tauri em `src-tauri/` e gera os artefatos de distribuição para Windows.

# Backend API — DFrezzingController (`api-python`)

API local construída com **Python + FastAPI + Uvicorn** responsável por autenticar, descobrir e controlar aparelhos de ar-condicionado **Hisense** e **Midea**, expondo um contrato REST unificado na porta `8000` (`http://127.0.0.1:8000`).

Este serviço pode ser executado de forma independente em desenvolvimento ou gerenciado automaticamente pelo executável desktop **Tauri v2** (`src-tauri/src/main.rs`).

---

## Funcionalidades Implementadas

* **Padrão Adapter Multi-Marca (`BaseAcAdapter`):**
  * **`HisenseAdapter` (`connectlife`):** Autenticação em nuvem ConnectLife, leitura de propriedades do aparelho, mapeamento de capacidades a partir de arquivos em `dump/` + `status_list` em tempo real, validação de comandos contra capacidades suportadas e renovação automática de sessão em caso de expiração de token (`_run_with_reconnect`).
  * **`MideaAdapter` (`msmart-ng`):** Descoberta local via UDP (`Discover.discover`), login nas nuvens `SmartHomeCloud` ou `NetHomePlusCloud` para obtenção de `token` e `key`, comunicação direta pela rede local (TCP porta `6444`) e recuperação automática caso o IP do aparelho mude via DHCP (`_run_with_dhcp_recovery`).
* **Leitura de Capacidades do Aparelho (`AcCapabilities`):** Informa dinamicamente ao frontend quais modos (`modes`), velocidades (`fanSpeeds`) e funções (`swing`, `eco`, `sleep`) o modelo conectado suporta.
* **Persistência Segura no Cofre do Windows (`session_store.py`):** Utiliza a biblioteca `keyring` (`SERVICE_NAME="DFrezzingController"`) para salvar e restaurar sessões tipadas (`HisenseSession` e `MideaSession`) diretamente no **Windows Credential Manager**, validando o limite de 2560 bytes (`UTF-16LE`).
* **Proteção contra Oscilação de Estado (Grace Window):** Mantém overrides temporários (`_pending_fields`) após comandos — `25s` para nuvem Hisense e `8s` para LAN Midea — evitando que leituras imediatas retornem valores antigos antes da propagação no aparelho. O parâmetro `?force=true` em `GET /ac/status` limpa esses overrides para leitura imediata.
* **Suporte a Celsius e Fahrenheit:** Conversão e envio de temperatura alvo (`targetTemp`, validada entre `16` e `30` °C) e unidade (`tempUnit`: `"C"` ou `"F"`).
* **Observabilidade e Tratamento Global de Erros:**
  * Headers `Server-Timing` e `X-Process-Time-Ms` em todas as requisições (`config/timing.py`).
  * Filtro `QuietStatusPollFilter` para evitar poluição de logs com `GET /ac/status` bem-sucedidos.
  * Middleware global que classifica falhas de autenticação (`401`), indisponibilidade de rede/aparelho (`502`) e erros internos (`500`) mantendo cabeçalhos CORS.

---

## Pré-requisitos por Fabricante

### Geral
* **Python 3.11+** instalado e disponível no `PATH`.

### Hisense (ConnectLife)
* Conta **ConnectLife** com e-mail e senha configurados (contas criadas apenas via login social Google/Apple precisam definir uma senha pelo app móvel).
* Aparelho já pareado no aplicativo ConnectLife e conectado ao Wi-Fi.

### Midea (MSmartHome / NetHome Plus)
* Conta **MSmartHome** ou **NetHome Plus** com e-mail e senha configurados.
* Computador e ar-condicionado conectados na **mesma sub-rede Wi-Fi/LAN**, com **isolamento de clientes (AP Isolation) desativado** no roteador.
* Portas liberadas na rede local: **UDP `6445` e `20086`** (descoberta) e **TCP `6444`** (controle e leitura).

---

## Instalação e Configuração

```powershell
cd api-python
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

*(Caso o PowerShell bloqueie a ativação da venv, execute `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` na sessão atual.)*

### Variáveis de Ambiente (`.env` opcional)
Copie o arquivo de exemplo para configurar variáveis opcionais:

```powershell
Copy-Item .env.example .env
```

Campos suportados por `config/config.py`:
* `CL_USER` / `CL_PASS`: credenciais Hisense para login automático na inicialização caso não haja sessão salva no `keyring`.
* `APP_TITLE`: título da aplicação FastAPI (padrão `"DFrezzingController API"`).
* `CORS_ORIGINS`: origens permitidas (padrão inclui `http://localhost:5173`, `http://127.0.0.1:5173` e `tauri://localhost`).

---

## Ferramentas de Diagnóstico dos Fabricantes

### Hisense — Dump de Propriedades (`connectlife`)
Para inspecionar o mapa de propriedades do modelo (ex.: `008-301.json` usado para resolução de capacidades):

```powershell
mkdir dump
cd dump
python -m connectlife.dump --username "seu_email@dominio.com" --password "sua_senha"
cd ..
```

> **Atenção:** Os arquivos em `dump/` podem conter identificadores privados do aparelho e são ignorados pelo Git.

### Midea — Descoberta e Consulta Local (`msmart-ng`)
```powershell
# Descobrir aparelhos na rede local (UDP)
python -m msmart.cli discover

# Descobrir e autenticar via nuvem
python -m msmart.cli discover --account "seu_email@dominio.com" --password "sua_senha"

# Consultar capacidades de um aparelho pelo IP local
python -m msmart.cli query <IP_DO_APARELHO> --auto --account "seu_email@dominio.com" --password "sua_senha" --capabilities
```

---

## Executando o Servidor

```powershell
uvicorn main:app --reload
```

* **URL Base:** `http://127.0.0.1:8000`
* **Swagger UI:** `http://127.0.0.1:8000/docs`
* **ReDoc:** `http://127.0.0.1:8000/redoc`

---

## Endpoints Disponíveis

### `GET /health`
Verifica se a API está operacional e se existe sessão ativa carregada em memória.

```json
{
  "status": "ok",
  "mode": "local",
  "hasSession": true,
  "brand": "midea"
}
```

### `POST /auth/login`
Autentica no fabricante informado (`"hisense"` ou `"midea"`), inicializa o adapter e salva a sessão no Windows Credential Manager.

```json
{
  "brand": "midea",
  "email": "usuario@dominio.com",
  "password": "sua_senha"
}
```

**Resposta (`200 OK`):**
```json
{
  "ok": true,
  "brand": "midea",
  "deviceName": "Ar-Condicionado Sala",
  "online": true
}
```

### `POST /auth/logout`
Remove a sessão do cofre de credenciais do Windows e limpa o adapter em memória.

```json
{
  "ok": true
}
```

### `GET /ac/status?force=false`
Retorna o estado atual normalizado (`AcStatus`) e as capacidades (`AcCapabilities`) do aparelho conectado. Use `force=true` para ignorar a janela de propagação pendente.

```json
{
  "brand": "midea",
  "deviceName": "Ar-Condicionado Sala",
  "power": true,
  "targetTemp": 22,
  "ambientTemp": 24,
  "mode": "cool",
  "fanSpeed": "auto",
  "swing": "off",
  "eco": false,
  "sleep": false,
  "tempUnit": "C",
  "capabilities": {
    "modes": ["cool", "dry", "fan", "auto"],
    "fanSpeeds": ["auto", "low", "medium", "high"],
    "swing": true,
    "eco": true,
    "sleep": true
  }
}
```

### `POST /ac/command`
Aplica alterações parciais (`AcCommand`) ao aparelho ativo e retorna o `AcStatus` atualizado. Aceita aliases em camelCase ou snake_case para `targetTemp`, `fanSpeed` e `tempUnit`.

```json
{
  "power": true,
  "mode": "cool",
  "targetTemp": 21,
  "fanSpeed": "medium",
  "swing": "vertical",
  "eco": false,
  "sleep": false,
  "tempUnit": "C"
}
```

---

## Valores de Domínio Suportados

| Campo | Valores / Limites | Observações |
| :--- | :--- | :--- |
| `brand` | `"hisense"`, `"midea"` | Fabricantes suportados |
| `power` | `true`, `false` | Estado de energia |
| `targetTemp` | `16` a `30` (°C) | Temperatura alvo |
| `ambientTemp` | `int` (°C) ou `null` | Sensor de temperatura ambiente |
| `mode` | `"auto"`, `"cool"`, `"dry"`, `"heat"`, `"fan"` | Modos de operação normalizados |
| `fanSpeed` | `"auto"`, `"low"`, `"medium"`, `"high"` | Velocidades de ventilação |
| `swing` | `"off"`, `"vertical"` | Movimento vertical das aletas |
| `eco` / `sleep` | `true`, `false` ou `null` | Modos nativos de economia e dormir |
| `tempUnit` | `"C"`, `"F"` ou `null` | Unidade de temperatura |

---

## Estrutura do Diretório

```text
api-python/
├── adapters/
│   ├── baseAdapter.py      # Contrato abstrato BaseAcAdapter
│   ├── hisenseAdapter.py   # Driver ConnectLife (nuvem + capacidades via dump)
│   └── mideaAdapter.py     # Driver M-Smart V3 (LAN + recuperação DHCP)
├── config/
│   ├── config.py           # Configurações via pydantic-settings
│   ├── logging.py          # Formatação e filtro de polling
│   ├── session.py          # SessionManager legado baseado em arquivo
│   └── timing.py           # Medição de etapas (Server-Timing)
├── enums/
│   ├── domainEnums.py      # Brand, WorkMode, FanSpeed, SwingMode, TempUnit
│   ├── hisenseEnums.py     # Códigos de propriedades Hisense
│   └── mideaEnums.py       # Constantes de rede Midea (porta 6444, tipo 0xAC)
├── mappers/
│   ├── hisenseMapper.py    # Conversão Domínio <-> ConnectLife e leitura de capabilities
│   └── mideaMapper.py      # Conversão Domínio <-> MSmart e leitura de capabilities
├── schemas/
│   ├── ac.py               # LoginRequest, AcCapabilities, AcStatus, AcCommand
│   └── session.py          # BaseSession, HisenseSession, MideaSession
├── dump/                   # Dumps JSON de propriedades Hisense (ignorado no Git)
├── main.py                 # Aplicação FastAPI, middlewares e rotas
├── session_store.py        # KeyringSessionManager (Windows Credential Manager)
├── pyproject.toml          # Metadados do pacote Python
└── requirements.txt        # Dependências pinadas
```

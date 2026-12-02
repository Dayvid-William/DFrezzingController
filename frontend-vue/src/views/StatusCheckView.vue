<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import {
  Activity,
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  Loader2,
  RefreshCw,
  Server,
  Thermometer,
  Wifi,
  WifiOff,
  XCircle,
} from 'lucide-vue-next';
import { acService } from '../api/acService';
import { authService, FriendlyAuthError } from '../api/authService';
import { formatTempValue, type AcStatus, type FanSpeed, type TempUnit } from '../types/ac';
import type { AuthDeviceResponse } from '../types/auth';

const props = defineProps<{
  device: AuthDeviceResponse;
  unit: TempUnit;
}>();

const emit = defineEmits<{
  back: [];
}>();

interface CheckStep {
  ok: boolean;
  label: string;
  detail: string;
  latencyMs: number | null;
}

const isChecking = ref(true);
const lastCheckedAt = ref<string>('');
const backendCheck = ref<CheckStep>({
  ok: false,
  label: 'Aguardando verificação...',
  detail: '',
  latencyMs: null,
});
const deviceCheck = ref<CheckStep>({
  ok: false,
  label: 'Aguardando verificação...',
  detail: '',
  latencyMs: null,
});
const acStatus = ref<AcStatus | null>(null);

const FAN_LABELS: Record<FanSpeed, string> = {
  auto: 'Automática',
  low: 'Baixa',
  medium: 'Média',
  high: 'Alta',
};

const MODE_LABELS: Record<string, string> = {
  cool: 'Refrigerar',
  heat: 'Aquecer',
  dry: 'Desumidificar',
  fan: 'Ventilar',
  auto: 'Automático',
};

const overallHealthy = computed(() => backendCheck.value.ok && deviceCheck.value.ok);

const ambientSensorText = computed(() => {
  if (!acStatus.value || acStatus.value.currentTemp === null) {
    return 'Não reportado pelo sensor';
  }
  const val = formatTempValue(acStatus.value.currentTemp, props.unit);
  return `${val}°${props.unit}`;
});

const targetTempText = computed(() => {
  if (!acStatus.value) return '--';
  const val = formatTempValue(acStatus.value.targetTemp, props.unit);
  return `${val}°${props.unit}`;
});

async function runDiagnostics() {
  isChecking.value = true;

  // 1. Verificar motor local FastAPI (/health)
  const t0 = performance.now();
  try {
    const health = await authService.getHealth();
    const ms = Math.round(performance.now() - t0);
    backendCheck.value = {
      ok: health.status === 'ok',
      label: 'Motor local operacional',
      detail: health.hasSession
          ? `Sessão ativa vinculada (${(health.brand ?? props.device.brand).toUpperCase()})`
          : 'Backend online, mas sem sessão ativa na memória',
      latencyMs: ms,
    };
  } catch (err) {
    const ms = Math.round(performance.now() - t0);
    backendCheck.value = {
      ok: false,
      label: 'Motor local inacessível',
      detail:
          err instanceof FriendlyAuthError
              ? err.message
              : 'Não foi possível conectar ao servidor Python na porta 8000.',
      latencyMs: ms,
    };
    deviceCheck.value = {
      ok: false,
      label: 'Verificação interrompida',
      detail: 'Restabeleça o backend local para consultar o ar-condicionado.',
      latencyMs: null,
    };
    acStatus.value = null;
    lastCheckedAt.value = new Date().toLocaleTimeString('pt-BR');
    isChecking.value = false;
    return;
  }

  // 2. Verificar comunicação e telemetria do ar-condicionado (/ac/status)
  const t1 = performance.now();
  try {
    const latest = await acService.getStatus();
    const ms = Math.round(performance.now() - t1);
    acStatus.value = latest;
    deviceCheck.value = {
      ok: latest.online,
      label: latest.online ? 'Aparelho online e respondendo' : 'Aparelho offline na rede',
      detail: latest.online
          ? `Telemetria sincronizada com ${latest.deviceName || props.device.deviceName}`
          : 'O driver respondeu, mas o aparelho consta como desconectado.',
      latencyMs: ms,
    };
  } catch (err) {
    const ms = Math.round(performance.now() - t1);
    acStatus.value = null;
    deviceCheck.value = {
      ok: false,
      label: 'Falha ao comunicar com o aparelho',
      detail:
          err instanceof FriendlyAuthError
              ? err.message
              : 'Tempo limite ou erro de rede ao consultar o estado do ar-condicionado.',
      latencyMs: ms,
    };
  } finally {
    lastCheckedAt.value = new Date().toLocaleTimeString('pt-BR');
    isChecking.value = false;
  }
}

onMounted(() => {
  runDiagnostics();
});
</script>

<template>
  <main class="status-shell">
    <div class="status-workspace">
      <!-- Cabeçalho -->
      <header class="status-header">
        <button type="button" class="back-btn" @click="emit('back')">
          <ArrowLeft :size="18" />
          <span>Voltar</span>
        </button>

        <div class="header-title">
          <Activity :size="18" class="accent-blue" />
          <h1>Diagnóstico e Status</h1>
        </div>

        <button
            type="button"
            class="recheck-btn"
            :disabled="isChecking"
            @click="runDiagnostics"
        >
          <RefreshCw :size="16" :class="{ spin: isChecking }" />
          <span>Testar novamente</span>
        </button>
      </header>

      <!-- Banner Resumo -->
      <section
          class="summary-banner"
          :class="{
          healthy: !isChecking && overallHealthy,
          unhealthy: !isChecking && !overallHealthy,
        }"
      >
        <Loader2 v-if="isChecking" :size="22" class="spin accent-blue" />
        <CheckCircle2 v-else-if="overallHealthy" :size="22" class="accent-green" />
        <AlertCircle v-else :size="22" class="accent-red" />

        <div class="summary-text">
          <strong>
            {{
              isChecking
                  ? 'Verificando conexão e telemetria...'
                  : overallHealthy
                      ? 'Conexão íntegra e aparelho pronto'
                      : 'Falha detectada na comunicação'
            }}
          </strong>
          <span>
            {{
              lastCheckedAt
                  ? `Última verificação às ${lastCheckedAt}`
                  : 'Executando testes de rede e driver...'
            }}
          </span>
        </div>
      </section>

      <!-- Cards de Conectividade -->
      <section class="checks-grid">
        <article class="check-card">
          <div class="card-top">
            <div class="card-icon blue">
              <Server :size="19" />
            </div>
            <span v-if="backendCheck.latencyMs !== null" class="latency-badge">
              {{ backendCheck.latencyMs }} ms
            </span>
          </div>

          <h2>API Local (FastAPI)</h2>
          <div class="state-line">
            <CheckCircle2 v-if="backendCheck.ok" :size="16" class="accent-green" />
            <XCircle v-else :size="16" class="accent-red" />
            <strong>{{ backendCheck.label }}</strong>
          </div>
          <p>{{ backendCheck.detail }}</p>
        </article>

        <article class="check-card">
          <div class="card-top">
            <div class="card-icon green">
              <Wifi v-if="deviceCheck.ok" :size="19" />
              <WifiOff v-else :size="19" />
            </div>
            <span v-if="deviceCheck.latencyMs !== null" class="latency-badge">
              {{ deviceCheck.latencyMs }} ms
            </span>
          </div>

          <h2>Aparelho ({{ device.brand === 'hisense' ? 'Hisense' : 'Midea' }})</h2>
          <div class="state-line">
            <CheckCircle2 v-if="deviceCheck.ok" :size="16" class="accent-green" />
            <XCircle v-else :size="16" class="accent-red" />
            <strong>{{ deviceCheck.label }}</strong>
          </div>
          <p>{{ deviceCheck.detail }}</p>
        </article>
      </section>

      <!-- Telemetria e Leitura do Sensor -->
      <section v-if="acStatus" class="telemetry-panel">
        <div class="panel-header">
          <Thermometer :size="16" class="accent-blue" />
          <span>TELEMETRIA ATUAL DO APARELHO</span>
        </div>

        <div class="telemetry-grid">
          <div class="telemetry-item">
            <span class="item-label">Sensor Ambiente</span>
            <strong class="item-value highlight-blue">{{ ambientSensorText }}</strong>
          </div>

          <div class="telemetry-item">
            <span class="item-label">Estado de Energia</span>
            <strong class="item-value" :class="{ 'highlight-green': acStatus.power }">
              {{ acStatus.power ? 'Ligado' : 'Desligado' }}
            </strong>
          </div>

          <div class="telemetry-item">
            <span class="item-label">Temperatura Alvo</span>
            <strong class="item-value">{{ targetTempText }}</strong>
          </div>

          <div class="telemetry-item">
            <span class="item-label">Modo Ativo</span>
            <strong class="item-value">
              {{ acStatus.eco ? 'Eco' : (MODE_LABELS[acStatus.mode] ?? acStatus.mode) }}
            </strong>
          </div>

          <div class="telemetry-item">
            <span class="item-label">Ventilação</span>
            <strong class="item-value">{{ FAN_LABELS[acStatus.fanSpeed] }}</strong>
          </div>

          <div class="telemetry-item">
            <span class="item-label">Recursos Ativos</span>
            <strong class="item-value">
              {{
                [
                  acStatus.swing ? 'Oscilar' : null,
                  acStatus.sleep ? 'Dormir' : null,
                ]
                    .filter(Boolean)
                    .join(', ') || 'Nenhum'
              }}
            </strong>
          </div>
        </div>
      </section>
    </div>
  </main>
</template>

<style scoped>
.status-shell {
  min-height: 100vh;
  width: 100%;
  display: flex;
  justify-content: center;
  padding: 26px 32px 32px;
  background:
      radial-gradient(circle at 50% 18%, rgba(30, 144, 255, 0.14) 0%, transparent 58%),
      #0D0D0D;
}

.status-workspace {
  width: 100%;
  max-width: 860px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.status-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.back-btn,
.recheck-btn {
  height: 40px;
  padding: 0 16px;
  border-radius: 999px;
  background: var(--surface);
  border: 1px solid var(--border);
  color: var(--text);
  font-size: 0.85rem;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  transition: border-color 0.15s ease, color 0.15s ease;
}

.back-btn:hover,
.recheck-btn:hover:not(:disabled) {
  border-color: var(--accent-2);
  color: var(--accent-2);
}

.recheck-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.header-title {
  display: flex;
  align-items: center;
  gap: 9px;
}

.header-title h1 {
  font-size: 1.15rem;
  font-weight: 700;
  color: var(--text);
}

.summary-banner {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 18px;
  padding: 16px 20px;
  display: flex;
  align-items: center;
  gap: 14px;
}

.summary-banner.healthy {
  border-color: rgba(0, 255, 133, 0.35);
  background: linear-gradient(90deg, rgba(0, 255, 133, 0.08), var(--surface));
}

.summary-banner.unhealthy {
  border-color: rgba(248, 113, 113, 0.4);
  background: linear-gradient(90deg, rgba(239, 68, 68, 0.1), var(--surface));
}

.summary-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.summary-text strong {
  font-size: 0.96rem;
  color: var(--text);
}

.summary-text span {
  font-size: 0.8rem;
  color: var(--muted);
}

.checks-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: 14px;
}

.check-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 20px;
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.card-icon {
  width: 38px;
  height: 38px;
  border-radius: 11px;
  display: grid;
  place-items: center;
}

.card-icon.blue {
  background: rgba(30, 144, 255, 0.14);
  color: var(--accent-2);
}

.card-icon.green {
  background: rgba(0, 255, 133, 0.12);
  color: var(--accent-1);
}

.latency-badge {
  font-size: 0.76rem;
  font-weight: 700;
  color: var(--muted);
  background: var(--bg);
  border: 1px solid var(--border);
  padding: 4px 10px;
  border-radius: 999px;
}

.check-card h2 {
  font-size: 0.84rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--muted);
}

.state-line {
  display: flex;
  align-items: center;
  gap: 7px;
}

.state-line strong {
  font-size: 0.96rem;
  color: var(--text);
}

.check-card p {
  font-size: 0.82rem;
  color: var(--muted);
  line-height: 1.45;
}

.telemetry-panel {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 22px;
  padding: 20px 24px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.panel-header {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 0.75rem;
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--muted);
}

.telemetry-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
  gap: 12px;
}

.telemetry-item {
  background: var(--bg);
  border: 1px solid rgba(255, 255, 255, 0.06);
  border-radius: 14px;
  padding: 13px 16px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.item-label {
  font-size: 0.76rem;
  color: var(--muted);
}

.item-value {
  font-size: 0.96rem;
  font-weight: 700;
  color: var(--text);
}

.highlight-blue {
  color: var(--accent-2);
}

.highlight-green {
  color: var(--accent-1);
}

.accent-blue {
  color: var(--accent-2);
}

.accent-green {
  color: var(--accent-1);
}

.accent-red {
  color: #F87171;
}

.spin {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 640px) {
  .status-shell {
    padding: 20px 16px 28px;
  }

  .status-header {
    flex-wrap: wrap;
  }
}
</style>
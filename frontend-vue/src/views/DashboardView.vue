<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, type Component } from 'vue';
import {
  Activity,
  AlertCircle,
  ArrowUpDown,
  CheckCircle2,
  Download,
  Droplets,
  Flame,
  Leaf,
  Loader2,
  LogOut,
  Moon,
  Power,
  RefreshCw,
  Snowflake,
  Sparkles,
  Thermometer,
  Wind,
  X,
} from 'lucide-vue-next';
import { acService } from '../api/acService';
import { FriendlyAuthError } from '../api/authService';
import { updateService, type UpdateCheckResult } from '../api/updateService';
import TemperatureControl from '../components/TemperatureControl.vue';
import {
  formatTempValue,
  getThermalColor,
  type AcCommandPayload,
  type AcMode,
  type AcStatus,
  type FanSpeed,
  type TempUnit,
} from '../types/ac';
import type { AuthDeviceResponse } from '../types/auth';

const props = defineProps<{
  device: AuthDeviceResponse;
  unit: TempUnit;
}>();

const emit = defineEmits<{
  logout: [];
  'open-status': [];
  'update:unit': [newUnit: TempUnit];
}>();

const status = ref<AcStatus | null>(null);
const lastConfirmedStatus = ref<AcStatus | null>(null);
const isInitialLoading = ref(true);
const isSyncing = ref(false);
const errorBanner = ref<{ title: string; message: string } | null>(null);

const isCheckingUpdate = ref(false);
const updateNotice = ref<UpdateCheckResult | null>(null);
const showLogoutConfirm = ref(false);

let pollTimer: number | undefined;
let verifyTimer: number | undefined;
let commandDebounceTimer: number | undefined;
let pendingDebouncedPayload: AcCommandPayload | null = null;
let commandSeq = 0;
let queuedPayload: AcCommandPayload | null = null;

type TrackedStatusKey =
    | 'power'
    | 'mode'
    | 'targetTemp'
    | 'fanSpeed'
    | 'swing'
    | 'eco'
    | 'sleep'
    | 'tempUnit';

interface PendingOverride {
  value: AcStatus[TrackedStatusKey];
  expiresAt: number;
}

const COMMAND_DEBOUNCE_MS = 300;
const POLL_INTERVAL_MS = 20000;
const PROPAGATION_GRACE_MS = 25000;
const pendingOverrides = new Map<TrackedStatusKey, PendingOverride>();

const shouldDebounceCommands = computed(() => props.device.brand === 'hisense');

interface ModeMenuItem {
  key: string;
  modeId?: AcMode;
  isEco?: boolean;
  label: string;
  icon: Component;
}

const BASE_MODE_OPTIONS: { id: AcMode; label: string; icon: Component }[] = [
  { id: 'cool', label: 'Refrigerar', icon: Snowflake },
  { id: 'heat', label: 'Aquecer', icon: Flame },
  { id: 'dry', label: 'Desumid.', icon: Droplets },
  { id: 'fan', label: 'Ventilar', icon: Wind },
  { id: 'auto', label: 'Auto', icon: Sparkles },
];

const FAN_OPTIONS: { id: FanSpeed; label: string; level: number }[] = [
  { id: 'auto', label: 'Auto', level: 0 },
  { id: 'low', label: 'Baixa', level: 1 },
  { id: 'medium', label: 'Média', level: 2 },
  { id: 'high', label: 'Alta', level: 3 },
];

const modeMenuItems = computed<ModeMenuItem[]>(() => {
  if (!status.value) return [];

  const supportedModes = status.value.capabilities.modes;
  const items: ModeMenuItem[] = BASE_MODE_OPTIONS
      .filter((m) => supportedModes.includes(m.id))
      .map((m) => ({
        key: m.id,
        modeId: m.id,
        label: m.label,
        icon: m.icon,
      }));

  if (status.value.capabilities.eco) {
    items.push({
      key: 'eco',
      isEco: true,
      label: 'Eco',
      icon: Leaf,
    });
  }

  return items;
});

const availableFans = computed(() => {
  if (!status.value) return [];
  const supported = status.value.capabilities.fanSpeeds;
  return FAN_OPTIONS.filter((f) => supported.includes(f.id));
});

const hasSecondaryActions = computed(() =>
    Boolean(status.value?.capabilities.swing || status.value?.capabilities.sleep)
);

const displayDeviceName = computed(
    () => status.value?.deviceName || props.device.deviceName || 'Ar-Condicionado'
);

const brandLabel = computed(() =>
    props.device.brand === 'hisense' ? 'Hisense' : 'Midea'
);

const ambientReading = computed(() => {
  if (status.value?.currentTemp === null || status.value?.currentTemp === undefined) {
    return null;
  }
  return `${formatTempValue(status.value.currentTemp, props.unit)}°${props.unit}`;
});

const ambientValueStyle = computed(() => {
  const current = status.value?.currentTemp;
  if (current === null || current === undefined) {
    return {
      color: 'var(--text)',
    };
  }

  const thermalHex = getThermalColor(current);
  return {
    color: 'transparent',
    backgroundImage: `linear-gradient(180deg, #FFFFFF 5%, ${thermalHex} 95%)`,
    WebkitBackgroundClip: 'text',
    WebkitTextFillColor: 'transparent',
  };
});

function isWindowActive(): boolean {
  if (typeof document === 'undefined') return true;
  return document.visibilityState === 'visible' && document.hasFocus();
}

function stopBackgroundPolling() {
  if (pollTimer !== undefined) {
    clearInterval(pollTimer);
    pollTimer = undefined;
  }
}

function startBackgroundPolling() {
  stopBackgroundPolling();
  if (!isWindowActive()) return;

  pollTimer = window.setInterval(() => {
    if (isWindowActive() && !isSyncing.value && !queuedPayload && pendingDebouncedPayload === null) {
      void fetchStatus(true);
    }
  }, POLL_INTERVAL_MS);
}

function handleVisibilityOrFocusChange() {
  if (isWindowActive()) {
    startBackgroundPolling();
    if (!isInitialLoading.value && !isSyncing.value && !queuedPayload && pendingDebouncedPayload === null) {
      void fetchStatus(true);
    }
  } else {
    stopBackgroundPolling();
  }
}

function isModeItemActive(item: ModeMenuItem): boolean {
  if (!status.value || !status.value.power) return false;
  if (item.isEco) return status.value.eco;
  return !status.value.eco && status.value.mode === item.modeId;
}

function handleModeItemClick(item: ModeMenuItem) {
  if (!status.value || !status.value.power) return;

  if (item.isEco) {
    if (!status.value.capabilities.eco) return;
    dispatchCommand({ eco: !status.value.eco });
    return;
  }

  if (item.modeId) {
    if (!status.value.capabilities.modes.includes(item.modeId)) return;
    dispatchCommand({
      mode: item.modeId,
      ...(status.value.eco ? { eco: false } : {}),
    });
  }
}

function handleUnitChange(nextUnit: TempUnit) {
  emit('update:unit', nextUnit);

  if (status.value) {
    dispatchCommand({
      tempUnit: nextUnit,
      temp_unit: nextUnit,
    });
  }
}

async function handleFindUpdate() {
  if (isCheckingUpdate.value) return;
  isCheckingUpdate.value = true;
  try {
    updateNotice.value = await updateService.checkForUpdates();
  } finally {
    isCheckingUpdate.value = false;
  }
}

function confirmLogout() {
  showLogoutConfirm.value = false;
  emit('logout');
}

function handleKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && showLogoutConfirm.value) {
    showLogoutConfirm.value = false;
  }
}

function filterUnsupportedFields(payload: AcCommandPayload): AcCommandPayload {
  if (!status.value) return payload;
  const caps = status.value.capabilities;
  const filtered: AcCommandPayload = { ...payload };

  if (filtered.mode !== undefined && !caps.modes.includes(filtered.mode)) {
    delete filtered.mode;
  }
  const fan = filtered.fanSpeed ?? filtered.fan_speed;
  if (fan !== undefined && !caps.fanSpeeds.includes(fan)) {
    delete filtered.fanSpeed;
    delete filtered.fan_speed;
  }
  if (filtered.swing !== undefined && !caps.swing) {
    delete filtered.swing;
  }
  if (filtered.eco !== undefined && !caps.eco) {
    delete filtered.eco;
  }
  if (filtered.sleep !== undefined && !caps.sleep) {
    delete filtered.sleep;
  }

  return filtered;
}

function payloadToStatusPatch(payload: AcCommandPayload): Partial<AcStatus> {
  const nextTemp = payload.targetTemp ?? payload.target_temp;
  const nextFan = payload.fanSpeed ?? payload.fan_speed;
  const nextUnit = payload.tempUnit ?? payload.temp_unit;

  return {
    ...(payload.power !== undefined ? { power: payload.power } : {}),
    ...(payload.mode !== undefined ? { mode: payload.mode } : {}),
    ...(nextTemp !== undefined ? { targetTemp: nextTemp } : {}),
    ...(nextFan !== undefined ? { fanSpeed: nextFan } : {}),
    ...(payload.swing !== undefined ? { swing: payload.swing } : {}),
    ...(payload.eco !== undefined ? { eco: payload.eco } : {}),
    ...(payload.sleep !== undefined ? { sleep: payload.sleep } : {}),
    ...(nextUnit !== undefined ? { tempUnit: nextUnit } : {}),
  };
}

function registerPendingOverrides(patch: Partial<AcStatus>) {
  const expiresAt = Date.now() + PROPAGATION_GRACE_MS;
  (Object.keys(patch) as TrackedStatusKey[]).forEach((key) => {
    const value = patch[key];
    if (value !== undefined) {
      pendingOverrides.set(key, { value, expiresAt });
    }
  });
}

function mergeWithPendingOverrides(incoming: AcStatus): AcStatus {
  const now = Date.now();
  const merged: AcStatus = { ...incoming };

  for (const [key, entry] of pendingOverrides.entries()) {
    if (now >= entry.expiresAt || incoming[key] === entry.value) {
      pendingOverrides.delete(key);
    } else {
      Object.assign(merged, { [key]: entry.value });
    }
  }

  return merged;
}

function scheduleVerificationSync() {
  if (verifyTimer) clearTimeout(verifyTimer);
  verifyTimer = window.setTimeout(() => {
    if (isWindowActive() && !isSyncing.value && !queuedPayload && pendingDebouncedPayload === null) {
      void fetchStatus(true);
    }
  }, 12000);
}

function clearPendingCommandDebounce() {
  if (commandDebounceTimer !== undefined) {
    clearTimeout(commandDebounceTimer);
    commandDebounceTimer = undefined;
  }
  pendingDebouncedPayload = null;
}

function flushDebouncedCommands() {
  if (commandDebounceTimer !== undefined) {
    clearTimeout(commandDebounceTimer);
    commandDebounceTimer = undefined;
  }
  if (!pendingDebouncedPayload) return;

  const payloadToSend = pendingDebouncedPayload;
  pendingDebouncedPayload = null;
  enqueueCommand(payloadToSend);
}

function handleDebouncedCommand(payload: AcCommandPayload) {
  if (!status.value) return;

  commandSeq += 1;
  if (verifyTimer) clearTimeout(verifyTimer);

  pendingDebouncedPayload = {
    ...(pendingDebouncedPayload ?? {}),
    ...payload,
  };
  const patch = payloadToStatusPatch(payload);

  status.value = {
    ...status.value,
    ...patch,
  };
  registerPendingOverrides(patch);
  errorBanner.value = null;

  if (commandDebounceTimer !== undefined) {
    clearTimeout(commandDebounceTimer);
  }

  commandDebounceTimer = window.setTimeout(() => {
    flushDebouncedCommands();
  }, COMMAND_DEBOUNCE_MS);
}

async function fetchStatus(silent = false) {
  const seqAtStart = commandSeq;
  if (!silent) {
    clearPendingCommandDebounce();
    pendingOverrides.clear();
    isSyncing.value = true;
  }

  try {
    const latest = await acService.getStatus(!silent);
    if (silent && seqAtStart !== commandSeq) return;

    lastConfirmedStatus.value = latest;
    status.value = silent ? mergeWithPendingOverrides(latest) : latest;
    console.debug('[Dashboard] Capabilities ativas:', latest.capabilities);
    errorBanner.value = null;
  } catch (err) {
    if (!silent) {
      handleError(err);
    }
  } finally {
    isInitialLoading.value = false;
    if (!silent && !queuedPayload && pendingDebouncedPayload === null) {
      isSyncing.value = false;
    }
  }
}

function enqueueCommand(payload: AcCommandPayload) {
  if (!status.value) return;

  const safePayload = filterUnsupportedFields(payload);
  if (Object.keys(safePayload).length === 0) return;

  commandSeq += 1;
  if (verifyTimer) clearTimeout(verifyTimer);

  const patch = payloadToStatusPatch(safePayload);

  status.value = {
    ...status.value,
    ...patch,
  };
  registerPendingOverrides(patch);
  errorBanner.value = null;

  queuedPayload = {
    ...(queuedPayload ?? {}),
    ...safePayload,
  };

  if (!isSyncing.value) {
    void flushCommandQueue();
  }
}

function dispatchCommand(payload: AcCommandPayload) {
  if (!status.value) return;

  const safePayload = filterUnsupportedFields(payload);
  if (Object.keys(safePayload).length === 0) return;

  const tempVal = safePayload.targetTemp ?? safePayload.target_temp;
  const fanVal = safePayload.fanSpeed ?? safePayload.fan_speed;
  const hasDebouncedKey = tempVal !== undefined || fanVal !== undefined;
  const hasOtherKeys = Object.keys(safePayload).some(
      (key) =>
          key !== 'targetTemp' &&
          key !== 'target_temp' &&
          key !== 'fanSpeed' &&
          key !== 'fan_speed'
  );

  if (hasDebouncedKey && !hasOtherKeys) {
    const normalizedPayload: AcCommandPayload = {
      ...(tempVal !== undefined ? { targetTemp: tempVal } : {}),
      ...(fanVal !== undefined ? { fanSpeed: fanVal } : {}),
    };

    if (shouldDebounceCommands.value) {
      handleDebouncedCommand(normalizedPayload);
    } else {
      enqueueCommand(normalizedPayload);
    }
    return;
  }

  if (pendingDebouncedPayload !== null) {
    const combinedPayload: AcCommandPayload = {
      ...pendingDebouncedPayload,
      ...safePayload,
      ...(tempVal !== undefined ? { targetTemp: tempVal } : {}),
      ...(fanVal !== undefined ? { fanSpeed: fanVal } : {}),
    };
    clearPendingCommandDebounce();
    enqueueCommand(combinedPayload);
    return;
  }

  enqueueCommand(safePayload);
}

async function flushCommandQueue() {
  if (isSyncing.value) return;
  isSyncing.value = true;

  try {
    while (queuedPayload) {
      const batch = queuedPayload;
      queuedPayload = null;
      const patch = payloadToStatusPatch(batch);

      try {
        const serverResponse = await acService.sendCommand(batch);
        lastConfirmedStatus.value = serverResponse;
        if (status.value) {
          status.value = mergeWithPendingOverrides(serverResponse);
        }
      } catch (err) {
        (Object.keys(patch) as TrackedStatusKey[]).forEach((key) => {
          pendingOverrides.delete(key);
          if (status.value && lastConfirmedStatus.value) {
            Object.assign(status.value, { [key]: lastConfirmedStatus.value[key] });
          }
        });
        handleError(err);
        break;
      }
    }
  } finally {
    isSyncing.value = false;
    scheduleVerificationSync();
  }
}

function handleError(err: unknown) {
  if (err instanceof FriendlyAuthError) {
    errorBanner.value = { title: err.title, message: err.message };
  } else {
    errorBanner.value = {
      title: 'Falha de comunicação',
      message: 'Não foi possível atualizar o estado do aparelho.',
    };
  }
}

onMounted(async () => {
  window.addEventListener('keydown', handleKeydown);
  window.addEventListener('focus', handleVisibilityOrFocusChange);
  window.addEventListener('blur', handleVisibilityOrFocusChange);
  document.addEventListener('visibilitychange', handleVisibilityOrFocusChange);

  await fetchStatus(false);
  startBackgroundPolling();
});

onUnmounted(() => {
  window.removeEventListener('keydown', handleKeydown);
  window.removeEventListener('focus', handleVisibilityOrFocusChange);
  window.removeEventListener('blur', handleVisibilityOrFocusChange);
  document.removeEventListener('visibilitychange', handleVisibilityOrFocusChange);

  stopBackgroundPolling();
  clearPendingCommandDebounce();
  if (verifyTimer) clearTimeout(verifyTimer);
});
</script>

<template>
  <main class="dashboard-shell">
    <div class="desktop-workspace">
      <header class="top-header">
        <div class="header-cluster left">
          <button
              type="button"
              class="header-circle-btn"
              :disabled="isSyncing"
              title="Atualizar leitura"
              @click="fetchStatus(false)"
          >
            <RefreshCw :size="17" :class="{ spin: isSyncing }" />
          </button>

          <button
              type="button"
              class="header-pill-btn"
              title="Abrir tela de diagnóstico e status"
              @click="emit('open-status')"
          >
            <Activity :size="15" />
            <span>Checar Status</span>
          </button>
        </div>

        <div class="header-center">
          <div class="title-line">
            <span
                class="online-indicator"
                :class="{ online: status?.online ?? device.online }"
            />
            <h1>{{ displayDeviceName }}</h1>
          </div>

          <div class="sensor-meta-row">
            <span>{{ brandLabel }}</span>
            <span class="meta-dot">•</span>
            <span class="sensor-badge" title="Temperatura capturada pelo sensor interno">
              <Thermometer :size="12" class="ambient-thermometer" />
              <span>
                Ambiente:
                <strong class="ambient-temp-value" :style="ambientValueStyle">
                  {{ ambientReading ?? '--' }}
                </strong>
              </span>
            </span>
          </div>
        </div>

        <div class="header-cluster right">
          <button
              type="button"
              class="header-pill-btn"
              :disabled="isCheckingUpdate"
              title="Verificar atualizações do software"
              @click="handleFindUpdate"
          >
            <Loader2 v-if="isCheckingUpdate" :size="15" class="spin" />
            <Download v-else :size="15" />
            <span>Find Update</span>
          </button>

          <button
              type="button"
              class="header-circle-btn danger-hover"
              title="Sair e trocar aparelho"
              @click="showLogoutConfirm = true"
          >
            <LogOut :size="17" />
          </button>
        </div>
      </header>

      <div v-if="updateNotice" class="update-toast" role="status">
        <div class="update-info">
          <CheckCircle2 :size="16" class="accent-green" />
          <span>
            <template v-if="updateNotice.updateAvailable">
              Nova versão <strong>v{{ updateNotice.latestVersion }}</strong> disponível (atual: v{{ updateNotice.currentVersion }}).
            </template>
            <template v-else>
              Você está na versão mais recente (<strong>v{{ updateNotice.currentVersion }}</strong>) • Verificado às {{ updateNotice.checkedAt }}
            </template>
          </span>
        </div>

        <button
            type="button"
            class="toast-close-btn"
            aria-label="Fechar aviso de atualização"
            @click="updateNotice = null"
        >
          <X :size="15" />
        </button>
      </div>

      <div v-if="errorBanner" class="error-box" role="alert">
        <AlertCircle :size="18" class="error-icon" />
        <div class="error-content">
          <strong>{{ errorBanner.title }}</strong>
          <p>{{ errorBanner.message }}</p>
        </div>
      </div>

      <div v-if="isInitialLoading" class="loading-box">
        <Loader2 :size="28" class="spin accent-blue" />
        <p>Conectando ao aparelho...</p>
      </div>

      <template v-else-if="status">
        <section class="hero-split">
          <nav class="modes-column" aria-label="Modos de operação">
            <button
                v-for="item in modeMenuItems"
                :key="item.key"
                type="button"
                class="mode-pill"
                :class="{ active: isModeItemActive(item) }"
                :disabled="!status.power"
                @click="handleModeItemClick(item)"
            >
              <component :is="item.icon" :size="19" class="mode-icon" />
              <span>{{ item.label }}</span>
            </button>
          </nav>

          <div class="center-control-column">
            <TemperatureControl
                :target-temp="status.targetTemp"
                :fan-speed="status.fanSpeed"
                :unit="unit"
                :disabled="!status.power"
                @change="(temp) => dispatchCommand({ targetTemp: temp })"
                @update:unit="handleUnitChange"
            />
          </div>
        </section>

        <div class="bottom-stack">
          <button
              type="button"
              class="power-banner-btn"
              :class="{ active: status.power }"
              @click="dispatchCommand({ power: !status.power })"
          >
            <Power :size="20" />
            <span>{{ status.power ? 'Desligar' : 'Ligar' }}</span>
          </button>

          <section class="bottom-dock">
            <template v-if="hasSecondaryActions">
              <div class="dock-actions-row">
                <button
                    v-if="status.capabilities.swing"
                    type="button"
                    class="dock-action"
                    :disabled="!status.power"
                    @click="dispatchCommand({ swing: !status.swing })"
                >
                  <span class="action-circle" :class="{ activeBlue: status.swing && status.power }">
                    <ArrowUpDown :size="22" />
                  </span>
                  <span class="action-label">Oscilar</span>
                </button>

                <button
                    v-if="status.capabilities.sleep"
                    type="button"
                    class="dock-action"
                    :disabled="!status.power"
                    @click="dispatchCommand({ sleep: !status.sleep })"
                >
                  <span class="action-circle" :class="{ activeBlue: status.sleep && status.power }">
                    <Moon :size="22" />
                  </span>
                  <span class="action-label">Dormir</span>
                </button>
              </div>

              <div class="dock-divider" />
            </template>

            <div class="dock-fan-group" :class="{ dimmed: !status.power }">
              <div class="fan-group-header">
                <Wind :size="15" class="fan-header-icon" />
                <span>INTENSIDADE DA VENTILAÇÃO</span>
              </div>

              <div class="fan-segmented" role="group" aria-label="Intensidade da ventilação">
                <button
                    v-for="fan in availableFans"
                    :key="fan.id"
                    type="button"
                    class="fan-option-btn"
                    :class="{ active: status.fanSpeed === fan.id && status.power }"
                    :disabled="!status.power"
                    @click="dispatchCommand({ fanSpeed: fan.id })"
                >
                  <Sparkles v-if="fan.level === 0" :size="15" />
                  <span v-else class="intensity-bars" aria-hidden="true">
                    <i
                        v-for="bar in 3"
                        :key="bar"
                        class="bar"
                        :class="[`bar-${bar}`, { filled: bar <= fan.level }]"
                    />
                  </span>
                  <span>{{ fan.label }}</span>
                </button>
              </div>
            </div>
          </section>
        </div>
      </template>
    </div>

    <div
        v-if="showLogoutConfirm"
        class="modal-backdrop"
        role="dialog"
        aria-modal="true"
        aria-labelledby="logout-modal-title"
        @click.self="showLogoutConfirm = false"
    >
      <div class="modal-card">
        <div class="modal-icon-badge">
          <LogOut :size="22" />
        </div>

        <h2 id="logout-modal-title">Desconectar aparelho?</h2>
        <p>
          Tem certeza que deseja sair de <strong>{{ displayDeviceName }}</strong>? Você precisará informar a conta novamente para controlar este ar-condicionado.
        </p>

        <div class="modal-actions">
          <button
              type="button"
              class="modal-btn cancel"
              @click="showLogoutConfirm = false"
          >
            Cancelar
          </button>

          <button
              type="button"
              class="modal-btn confirm-danger"
              @click="confirmLogout"
          >
            Sair
          </button>
        </div>
      </div>
    </div>
  </main>
</template>

<style scoped>
.dashboard-shell {
  min-height: 100vh;
  width: 100%;
  display: flex;
  justify-content: center;
  padding: 24px 32px 28px;
  background-color: #0D0D0D;
}

.desktop-workspace {
  width: 100%;
  max-width: 860px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 16px;
}

.top-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.header-cluster {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.header-circle-btn {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  background: rgba(22, 22, 22, 0.78);
  border: 1px solid rgba(255, 255, 255, 0.10);
  color: var(--muted);
  display: grid;
  place-items: center;
  cursor: pointer;
  flex-shrink: 0;
  transition: border-color 0.15s ease, color 0.15s ease;
}

.header-circle-btn:hover:not(:disabled) {
  border-color: var(--accent-2);
  color: var(--accent-2);
}

.header-circle-btn.danger-hover:hover:not(:disabled) {
  border-color: #F87171;
  color: #F87171;
}

.header-circle-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.header-pill-btn {
  height: 38px;
  padding: 0 14px;
  border-radius: 999px;
  background: rgba(22, 22, 22, 0.78);
  border: 1px solid rgba(255, 255, 255, 0.10);
  color: var(--muted);
  font-size: 0.8rem;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  gap: 7px;
  cursor: pointer;
  transition: border-color 0.15s ease, color 0.15s ease, background-color 0.15s ease;
}

.header-pill-btn:hover:not(:disabled) {
  border-color: var(--accent-2);
  color: var(--accent-2);
  background: rgba(30, 144, 255, 0.10);
}

.header-pill-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.header-center {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  min-width: 0;
}

.title-line {
  display: flex;
  align-items: center;
  gap: 8px;
  max-width: 100%;
}

.online-indicator {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: #EF4444;
  flex-shrink: 0;
}

.online-indicator.online {
  background: var(--accent-1);
}

.title-line h1 {
  font-size: 1.15rem;
  font-weight: 700;
  color: var(--text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.sensor-meta-row {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  margin-top: 4px;
  font-size: 0.78rem;
  color: var(--muted);
}

.meta-dot {
  opacity: 0.5;
}

.sensor-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 9px;
  border-radius: 999px;
  background: rgba(22, 22, 22, 0.72);
  border: 1px solid rgba(255, 255, 255, 0.08);
  color: var(--muted);
}

.ambient-thermometer {
  color: var(--accent-2);
  flex-shrink: 0;
}

.ambient-temp-value {
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  background-clip: text;
  transition: background-image 0.2s ease, color 0.2s ease;
}

.update-toast {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 14px;
  border-radius: 12px;
  background: rgba(22, 22, 22, 0.9);
  border: 1px solid rgba(0, 255, 133, 0.28);
  font-size: 0.82rem;
  color: var(--muted);
}

.update-info {
  display: flex;
  align-items: center;
  gap: 8px;
}

.update-info strong {
  color: var(--text);
}

.accent-green {
  color: var(--accent-1);
  flex-shrink: 0;
}

.toast-close-btn {
  background: transparent;
  border: none;
  color: var(--muted);
  display: grid;
  place-items: center;
  cursor: pointer;
  padding: 4px;
}

.toast-close-btn:hover {
  color: var(--text);
}

.hero-split {
  display: grid;
  grid-template-columns: 210px 1fr;
  align-items: center;
  gap: 40px;
  padding: 4px 0;
}

.modes-column {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.mode-pill {
  width: 100%;
  height: 46px;
  padding: 0 20px;
  border-radius: 999px;
  background: rgba(22, 22, 22, 0.55);
  border: 1px solid rgba(255, 255, 255, 0.06);
  color: var(--muted);
  font-size: 0.9rem;
  font-weight: 600;
  display: flex;
  align-items: center;
  gap: 12px;
  cursor: pointer;
  transition: background-color 0.15s ease, color 0.15s ease, border-color 0.15s ease;
}

.mode-pill:hover:not(:disabled):not(.active) {
  background: rgba(30, 144, 255, 0.14);
  border-color: var(--accent-2);
  color: var(--accent-2);
}

.mode-pill.active {
  background: var(--accent-1);
  border-color: var(--accent-1);
  color: #05140C;
  font-weight: 700;
}

.mode-pill:disabled {
  opacity: 0.42;
  cursor: not-allowed;
}

.mode-icon {
  flex-shrink: 0;
}

.center-control-column {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  justify-content: center;
  padding-right: 0;
}

.bottom-stack {
  width: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 16px;
}

.power-banner-btn {
  min-width: 220px;
  height: 48px;
  padding: 0 32px;
  border-radius: 999px;
  background: rgba(22, 22, 22, 0.92);
  border: 1px solid rgba(0, 255, 133, 0.45);
  color: var(--accent-1);
  font-size: 0.96rem;
  font-weight: 700;
  letter-spacing: 0.01em;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  cursor: pointer;
  transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease, transform 0.1s ease, box-shadow 0.2s ease;
}

.power-banner-btn:hover:not(:disabled):not(.active) {
  background: rgba(0, 255, 133, 0.12);
  border-color: var(--accent-1);
}

.power-banner-btn.active {
  background: var(--accent-1);
  border-color: var(--accent-1);
  color: #05140C;
  box-shadow: 0 8px 24px rgba(0, 255, 133, 0.20);
}

.power-banner-btn.active:hover:not(:disabled) {
  background: var(--accent-2);
  border-color: var(--accent-2);
  color: #FFFFFF;
  box-shadow: 0 8px 24px rgba(30, 144, 255, 0.26);
}

.power-banner-btn:active:not(:disabled) {
  transform: scale(0.97);
}

.power-banner-btn:disabled {
  opacity: 0.48;
  cursor: not-allowed;
}

.bottom-dock {
  width: 100%;
  background: rgba(22, 22, 22, 0.92);
  border: 1px solid var(--border);
  border-radius: 26px;
  padding: 20px 28px 22px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.dock-actions-row {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 64px;
}

.dock-action {
  background: transparent;
  border: none;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  padding: 4px;
}

.dock-action:disabled {
  opacity: 0.42;
  cursor: not-allowed;
}

.action-circle {
  width: 52px;
  height: 52px;
  border-radius: 50%;
  background: var(--bg);
  border: 1px solid var(--border);
  color: var(--muted);
  display: grid;
  place-items: center;
  transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease, transform 0.1s ease;
}

.dock-action:hover:not(:disabled) .action-circle {
  border-color: var(--accent-2);
  color: var(--accent-2);
}

.dock-action:active:not(:disabled) .action-circle {
  transform: scale(0.94);
}

.action-circle.activeBlue {
  background: rgba(30, 144, 255, 0.15);
  border-color: var(--accent-2);
  color: var(--accent-2);
}

.action-label {
  font-size: 0.82rem;
  font-weight: 600;
  color: var(--muted);
  text-align: center;
}

.dock-divider {
  width: 100%;
  height: 1px;
  background: rgba(255, 255, 255, 0.07);
}

.dock-fan-group {
  display: flex;
  flex-direction: column;
  gap: 11px;
  transition: opacity 0.2s ease;
}

.dock-fan-group.dimmed {
  opacity: 0.48;
}

.fan-group-header {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.09em;
  color: var(--muted);
}

.fan-header-icon {
  color: var(--accent-2);
}

.fan-segmented {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(110px, 1fr));
  gap: 8px;
}

.fan-option-btn {
  height: 42px;
  padding: 0 14px;
  border-radius: 12px;
  background: rgba(13, 13, 13, 0.82);
  border: 1px solid rgba(255, 255, 255, 0.07);
  color: var(--muted);
  font-size: 0.85rem;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 9px;
  cursor: pointer;
  transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease;
}

.fan-option-btn:hover:not(:disabled):not(.active) {
  border-color: var(--accent-2);
  background: rgba(30, 144, 255, 0.12);
  color: var(--accent-2);
}

.fan-option-btn.active {
  border-color: var(--accent-2);
  background: rgba(30, 144, 255, 0.18);
  color: var(--text);
  font-weight: 700;
}

.fan-option-btn:disabled {
  cursor: not-allowed;
}

.intensity-bars {
  display: inline-flex;
  align-items: flex-end;
  gap: 2.5px;
  height: 13px;
}

.intensity-bars .bar {
  display: block;
  width: 3px;
  border-radius: 2px;
  background: rgba(255, 255, 255, 0.2);
  transition: background-color 0.15s ease;
}

.intensity-bars .bar-1 {
  height: 5px;
}

.intensity-bars .bar-2 {
  height: 9px;
}

.intensity-bars .bar-3 {
  height: 13px;
}

.fan-option-btn.active .intensity-bars .bar.filled {
  background: var(--accent-1);
}

.fan-option-btn:not(.active) .intensity-bars .bar.filled {
  background: var(--muted);
}

.modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 60;
  background: rgba(0, 0, 0, 0.74);
  backdrop-filter: blur(4px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
}

.modal-card {
  width: 100%;
  max-width: 400px;
  background: #161616;
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 22px;
  padding: 24px;
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  gap: 12px;
  box-shadow: 0 20px 50px rgba(0, 0, 0, 0.65);
}

.modal-icon-badge {
  width: 48px;
  height: 48px;
  border-radius: 14px;
  background: rgba(239, 68, 68, 0.14);
  border: 1px solid rgba(239, 68, 68, 0.32);
  color: #F87171;
  display: grid;
  place-items: center;
  margin-bottom: 2px;
}

.modal-card h2 {
  font-size: 1.08rem;
  font-weight: 700;
  color: var(--text);
}

.modal-card p {
  font-size: 0.85rem;
  color: var(--muted);
  line-height: 1.45;
}

.modal-card p strong {
  color: var(--text);
  font-weight: 600;
}

.modal-actions {
  width: 100%;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
  margin-top: 8px;
}

.modal-btn {
  height: 42px;
  border-radius: 12px;
  font-size: 0.88rem;
  font-weight: 700;
  cursor: pointer;
  transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease;
}

.modal-btn.cancel {
  background: var(--bg);
  border: 1px solid var(--border);
  color: var(--muted);
}

.modal-btn.cancel:hover {
  border-color: var(--accent-2);
  color: var(--text);
}

.modal-btn.confirm-danger {
  background: #EF4444;
  border: 1px solid #EF4444;
  color: #FFFFFF;
}

.modal-btn.confirm-danger:hover {
  background: #DC2626;
  border-color: #DC2626;
}

.loading-box {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 20px;
  padding: 64px 20px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  color: var(--muted);
  font-size: 0.9rem;
}

.accent-blue {
  color: var(--accent-2);
}

.error-box {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  background: rgba(239, 68, 68, 0.1);
  border: 1px solid rgba(239, 68, 68, 0.35);
  padding: 12px 14px;
  border-radius: 12px;
}

.error-icon {
  flex-shrink: 0;
  margin-top: 2px;
  color: #F87171;
}

.error-content {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.error-content strong {
  font-size: 0.86rem;
  color: #FCA5A5;
}

.error-content p {
  font-size: 0.8rem;
  color: #FECACA;
  line-height: 1.4;
}

.spin {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 720px) {
  .dashboard-shell {
    padding: 20px 16px 28px;
  }

  .header-pill-btn span {
    display: none;
  }

  .header-pill-btn {
    width: 38px;
    padding: 0;
    justify-content: center;
  }

  .hero-split {
    grid-template-columns: 130px 1fr;
    gap: 12px;
    padding: 6px 0;
  }

  .center-control-column {
    align-items: flex-end;
    padding-right: 0;
  }

  .dock-actions-row {
    gap: 32px;
  }

  .fan-segmented {
    grid-template-columns: repeat(2, 1fr);
  }

  .bottom-dock {
    padding: 20px 16px;
  }
}
</style>
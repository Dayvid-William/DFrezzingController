<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { authService } from './api/authService';
import type { TempUnit } from './types/ac';
import type { AuthDeviceResponse } from './types/auth';
import DashboardView from './views/DashboardView.vue';
import LoginView from './views/LoginView.vue';
import StatusCheckView from './views/StatusCheckView.vue';

const UNIT_STORAGE_KEY = 'dfrezzing_temp_unit';
const savedUnit = localStorage.getItem(UNIT_STORAGE_KEY);
const tempUnit = ref<TempUnit>(savedUnit === 'F' ? 'F' : 'C');

const connectedDevice = ref<AuthDeviceResponse | null>(null);
const checkingSession = ref(true);
const activeScreen = ref<'dashboard' | 'status'>('dashboard');

function handleUnitChange(unit: TempUnit) {
  tempUnit.value = unit;
  localStorage.setItem(UNIT_STORAGE_KEY, unit);
}

onMounted(async () => {
  try {
    const health = await authService.getHealth();
    if (health.hasSession && health.brand) {
      connectedDevice.value = {
        brand: health.brand,
        deviceName: 'Ar-Condicionado',
        online: true,
      };
    }
  } catch {
    // Backend offline: mantém na tela de login
  } finally {
    checkingSession.value = false;
  }
});

async function handleLogout() {
  try {
    await authService.logout();
  } finally {
    connectedDevice.value = null;
    activeScreen.value = 'dashboard';
  }
}
</script>

<template>
  <div v-if="checkingSession" class="center-screen">
    Verificando sessão...
  </div>

  <LoginView
      v-else-if="!connectedDevice"
      @authenticated="connectedDevice = $event"
  />

  <StatusCheckView
      v-else-if="activeScreen === 'status'"
      :device="connectedDevice"
      :unit="tempUnit"
      @back="activeScreen = 'dashboard'"
  />

  <DashboardView
      v-else
      :device="connectedDevice"
      :unit="tempUnit"
      @update:unit="handleUnitChange"
      @open-status="activeScreen = 'status'"
      @logout="handleLogout"
  />
</template>

<style scoped>
.center-screen {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  color: var(--muted);
  font-size: 0.9rem;
}
</style>
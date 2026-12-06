import { FriendlyAuthError } from './authService';
import type {
    AcCommandPayload,
    AcMode,
    AcStatus,
    FanSpeed,
    TempUnit,
} from '../types/ac.ts';

const BASE_URL = (import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000').replace(
    '://localhost',
    '://127.0.0.1'
);

const DEFAULT_MODES: AcMode[] = ['cool', 'heat', 'dry', 'fan', 'auto'];
const DEFAULT_FANS: FanSpeed[] = ['auto', 'low', 'medium', 'high'];

function normalizeStatus(raw: Record<string, any>): AcStatus {
    const caps = raw.capabilities ?? {};
    const rawTempUnit = raw.tempUnit ?? raw.temp_unit;
    const tempUnit: TempUnit | undefined =
        rawTempUnit === 'C' || rawTempUnit === 'F' ? rawTempUnit : undefined;

    return {
        power: Boolean(raw.power ?? raw.is_on ?? false),
        mode: (raw.mode ?? 'cool') as AcMode,
        targetTemp: Number(raw.targetTemp ?? raw.target_temp ?? 22),
        currentTemp:
            raw.ambientTemp !== undefined && raw.ambientTemp !== null
                ? Number(raw.ambientTemp)
                : raw.current_temp !== undefined && raw.current_temp !== null
                    ? Number(raw.current_temp)
                    : raw.currentTemp !== undefined && raw.currentTemp !== null
                        ? Number(raw.currentTemp)
                        : null,
        fanSpeed: (raw.fanSpeed ?? raw.fan_speed ?? 'auto') as FanSpeed,
        swing: Boolean(raw.swing ?? raw.vertical_swing ?? false),
        eco: Boolean(raw.eco ?? raw.eco_mode ?? false),
        sleep: Boolean(raw.sleep ?? raw.sleep_mode ?? false),
        online: raw.online !== undefined ? Boolean(raw.online) : true,
        deviceName: raw.deviceName ?? raw.device_name,
        ...(tempUnit ? { tempUnit } : {}),
        capabilities: {
            modes: Array.isArray(caps.modes ?? raw.supported_modes)
                ? (caps.modes ?? raw.supported_modes)
                : DEFAULT_MODES,
            fanSpeeds: Array.isArray(caps.fan_speeds ?? caps.fanSpeeds ?? raw.supported_fan_speeds)
                ? (caps.fan_speeds ?? caps.fanSpeeds ?? raw.supported_fan_speeds)
                : DEFAULT_FANS,
            swing: caps.swing !== undefined ? Boolean(caps.swing) : true,
            eco: caps.eco !== undefined ? Boolean(caps.eco) : true,
            sleep: caps.sleep !== undefined ? Boolean(caps.sleep) : true,
        },
    };
}

async function acRequest(
    path: string,
    options?: RequestInit,
    timeoutMs = 12000
): Promise<AcStatus> {
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), timeoutMs);

    let response: Response;

    try {
        response = await fetch(`${BASE_URL}${path}`, {
            headers: { 'Content-Type': 'application/json' },
            signal: controller.signal,
            ...options,
        });
    } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') {
            throw new FriendlyAuthError(
                'Aparelho demorou a responder',
                'O comando excedeu o tempo limite. Verifique a conexão Wi-Fi do ar-condicionado.'
            );
        }

        throw new FriendlyAuthError(
            'Backend indisponível',
            'Não foi possível comunicar com o motor local (porta 8000).'
        );
    } finally {
        clearTimeout(timer);
    }

    if (!response.ok) {
        const body = await response.json().catch(() => null);
        const detail = typeof body?.detail === 'string' ? body.detail : '';

        if (response.status === 401) {
            throw new FriendlyAuthError(
                'Sessão expirada',
                detail || 'Faça login novamente para reconectar ao aparelho.'
            );
        }

        if (response.status === 502 || response.status === 504) {
            throw new FriendlyAuthError(
                'Aparelho offline na rede',
                'Não foi possível alcançar o ar-condicionado. Verifique se ele está energizado e conectado ao Wi-Fi.'
            );
        }

        throw new FriendlyAuthError(
            'Falha ao enviar comando',
            detail || 'O aparelho rejeitou ou não processou a alteração solicitada.'
        );
    }

    const data = await response.json();
    return normalizeStatus(data);
}

export const acService = {
    getStatus: (force = false): Promise<AcStatus> =>
        acRequest(force ? '/ac/status?force=true' : '/ac/status', undefined, 10000),

    sendCommand: (command: AcCommandPayload): Promise<AcStatus> =>
        acRequest(
            '/ac/command',
            {
                method: 'POST',
                body: JSON.stringify(command),
            },
            12000
        ),
};
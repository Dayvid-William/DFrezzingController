export type AcMode = 'cool' | 'heat' | 'dry' | 'fan' | 'auto';
export type FanSpeed = 'auto' | 'low' | 'medium' | 'high';
export type TempUnit = 'C' | 'F';

export interface AcCapabilities {
    modes: AcMode[];
    fanSpeeds: FanSpeed[];
    swing: boolean;
    eco: boolean;
    sleep: boolean;
}

export interface AcStatus {
    power: boolean;
    mode: AcMode;
    targetTemp: number;
    currentTemp: number | null;
    fanSpeed: FanSpeed;
    swing: boolean;
    eco: boolean;
    sleep: boolean;
    online: boolean;
    deviceName?: string;
    tempUnit?: TempUnit;
    capabilities: AcCapabilities;
}

export interface AcCommandPayload {
    power?: boolean;
    mode?: AcMode;
    targetTemp?: number;
    target_temp?: number;
    fanSpeed?: FanSpeed;
    fan_speed?: FanSpeed;
    swing?: boolean;
    eco?: boolean;
    sleep?: boolean;
    tempUnit?: TempUnit;
    temp_unit?: TempUnit;
}

export const MIN_TEMP = 16;
export const MAX_TEMP = 30;

export function formatTempValue(celsius: number, unit: TempUnit): number {
    if (unit === 'F') {
        return Math.round((celsius * 9) / 5 + 32);
    }
    return Math.round(celsius);
}

/**
 * Escala térmica dinâmica de 8 cores (azul glacial -> verde neon -> vermelho)
 */
const THERMAL_PALETTE_8: readonly string[] = [
    '#00B4FF', // 0: 16°C - 17°C (Azul glacial)
    '#1E90FF', // 1: 18°C - 19°C (Azul elétrico)
    '#00E5CC', // 2: 20°C - 21°C (Ciano)
    '#00FF85', // 3: 22°C - 23°C (Verde neon)
    '#A3FF12', // 4: 24°C - 25°C (Verde lima)
    '#FFD60A', // 5: 26°C - 27°C (Amarelo)
    '#FF7A00', // 6: 28°C - 29°C (Laranja)
    '#FF3B30', // 7: 30°C        (Vermelho)
];

export function getThermalColor(tempCelsius: number): string {
    const clamped = Math.max(MIN_TEMP, Math.min(MAX_TEMP, Math.round(tempCelsius)));
    const index = Math.min(
        THERMAL_PALETTE_8.length - 1,
        Math.floor((clamped - MIN_TEMP) / 2)
    );
    return THERMAL_PALETTE_8[index];
}
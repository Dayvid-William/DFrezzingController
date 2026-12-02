export type Brand = 'hisense' | 'midea';

export interface BrandOption {
    id: Brand;
    label: string;
    platform: string;
    hint: string;
    supportsManualIp?: boolean;
}

export const AVAILABLE_BRANDS: BrandOption[] = [
    {
        id: 'hisense',
        label: 'Hisense',
        platform: 'ConnectLife',
        hint: 'Use as credenciais da sua conta ConnectLife.',
    },
    {
        id: 'midea',
        label: 'Midea / SmartHome',
        platform: 'MSmart / LAN',
        hint: 'Use as credenciais da conta SmartHome (mesma rede Wi-Fi do aparelho).',
        supportsManualIp: true,
    },
];

export interface LoginPayload {
    brand: Brand;
    email: string;
    password: string;
    ip?: string;
}

export interface AuthDeviceResponse {
    brand: Brand;
    deviceName: string;
    online: boolean;
}

export interface HealthResponse {
    status: 'ok';
    hasSession: boolean;
    brand?: Brand | null;
}
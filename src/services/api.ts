/**
 * HelioWise Centralized API Client Layer
 * Coordinates frontend interaction with FastAPI Authentication, Telemetry, and Intelligence endpoints.
 * Compatible with Android Studio Emulator (10.0.2.2), physical devices, and local dev.
 */

import { Platform } from 'react-native';
import Constants from 'expo-constants';
import * as Device from 'expo-device';

export function getApiBaseUrl(): string {
  if (process.env.EXPO_PUBLIC_API_URL) {
    return process.env.EXPO_PUBLIC_API_URL;
  }

  // Extract host IP from Expo dev server (Metro) which the device is connected to
  const hostUri =
    Constants.expoConfig?.hostUri ||
    (Constants as any).manifest?.debuggerHost ||
    (Constants as any).manifest2?.extra?.expoGo?.debuggerHost;
  const devServerHost = hostUri ? hostUri.split(':')[0] : null;

  if (Platform.OS === 'android') {
    // If devServerHost is detected (Expo Go / Dev Client on physical phone or emulator)
    if (devServerHost && devServerHost !== 'localhost' && devServerHost !== '127.0.0.1') {
      return `http://${devServerHost}:8000/api/v1`;
    }
    // Physical device fallback using current host LAN IP
    if (Device.isDevice) {
      return 'http://10.165.139.157:8000/api/v1';
    }
    // Android Studio Emulator standard loopback
    return 'http://10.0.2.2:8000/api/v1';
  }

  if (Platform.OS === 'ios') {
    if (devServerHost && devServerHost !== 'localhost' && devServerHost !== '127.0.0.1') {
      return `http://${devServerHost}:8000/api/v1`;
    }
    return 'http://localhost:8000/api/v1';
  }

  return 'http://localhost:8000/api/v1';
}

export const API_BASE_URL = getApiBaseUrl();

let currentAuthToken: string | null = null;

export function setAuthToken(token: string | null) {
  currentAuthToken = token;
}

export function getAuthToken(): string | null {
  return currentAuthToken;
}

async function request<T>(endpoint: string, options?: RequestInit): Promise<T> {
  const baseUrl = getApiBaseUrl();
  const url = `${baseUrl}${endpoint}`;
  try {
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      Accept: 'application/json',
      ...(options?.headers as Record<string, string> || {}),
    };

    if (currentAuthToken && !headers['Authorization']) {
      headers['Authorization'] = `Bearer ${currentAuthToken}`;
    }

    const res = await fetch(url, {
      ...options,
      headers,
    });

    if (!res.ok) {
      let errorDetail = `API Error ${res.status}`;
      try {
        const errJson = await res.json();
        errorDetail = errJson.detail || errorDetail;
      } catch {
        const errText = await res.text();
        if (errText) errorDetail = errText;
      }
      throw new Error(errorDetail);
    }

    return (await res.json()) as T;
  } catch (error) {
    console.warn(`[HelioWise API] Fetch failed for ${endpoint}:`, error);
    throw error;
  }
}

export const api = {
  // Authentication & User Identity
  signup: (payload: { email: string; password: string; full_name: string; phone?: string; role?: string }) =>
    request<{ access_token: string; token_type: string; user: any }>('/auth/signup', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  login: (payload: { email: string; password: string }) =>
    request<{ access_token: string; token_type: string; user: any }>('/auth/login', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getMe: () => request<any>('/auth/me'),

  updateProfile: (payload: { full_name?: string; phone?: string; primary_installation_id?: string }) =>
    request<any>('/auth/me', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  forgotPassword: (email: string) =>
    request<{ status: string; message: string }>('/auth/forgot-password', {
      method: 'POST',
      body: JSON.stringify({ email }),
    }),

  // Installations & Multi-plant
  getInstallations: () => request<{ total: number; installations: any[] }>('/installations'),
  getInstallation: (id: string) => request<any>(`/installations/${id}`),
  getMapSummary: () => request<any[]>('/installations/map-summary'),

  // Weather & Location Ingestion
  getWeather: (id: string) => request<any>(`/weather/${id}`),
  getWeatherByCoordinates: (latitude: number, longitude: number, horizon_hours = 48) =>
    request<any>(`/weather/coordinates?latitude=${latitude}&longitude=${longitude}&horizon_hours=${horizon_hours}`),

  // Forecasting & Uncertainty
  predictForecast: (samples: any[]) =>
    request<any>('/forecast/predict', {
      method: 'POST',
      body: JSON.stringify({ samples }),
    }),
  getForecastTimeline: (params?: { installation_id?: string; range?: string; confidence_level?: number }) => {
    const query = new URLSearchParams();
    if (params?.installation_id) query.append('installation_id', params.installation_id);
    if (params?.range) query.append('range', params.range);
    if (params?.confidence_level) query.append('confidence_level', String(params.confidence_level));
    const qs = query.toString();
    return request<any>(`/forecast/timeline${qs ? `?${qs}` : ''}`);
  },
  getForecastRisk: (id: string) => request<any>(`/forecast/risk/${id}`),

  // Digital Twin Simulation
  runSimulation: (payload: {
    installation_id: string;
    scenario_name: string;
    capacity_kw: number;
    efficiency_pct: number;
    degradation_pct?: number;
    soiling_loss_pct?: number;
    shading_loss_pct?: number;
    temp_coefficient_pct?: number;
    battery_capacity_kwh?: number;
    save_scenario?: boolean;
  }) =>
    request<any>('/simulations', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getSimulationHistory: (id: string) => request<any[]>(`/simulations/${id}`),

  // Financial Intelligence
  getFinancials: (id: string) => request<any>(`/financial/${id}`),
  updateFinancialConfig: (payload: {
    installation_id: string;
    electricity_tariff_per_kwh?: number;
    feed_in_tariff_per_kwh?: number;
    installation_cost?: number;
    currency?: string;
  }) =>
    request<any>('/financial/configuration', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Battery Optimization
  getBatteryOptimization: (id: string) => request<any>(`/battery/${id}`),
  runBatteryOptimization: (payload: {
    installation_id: string;
    custom_capacity_kwh?: number;
    custom_min_soc?: number;
    custom_max_soc?: number;
  }) =>
    request<any>('/battery/optimization', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Anomaly Intelligence & Health
  getPlantHealth: (id: string) => request<any>(`/anomalies/${id}/health`),
  getAnomalies: (id: string) => request<any[]>(`/anomalies/${id}`),
  getAllAnomalies: () => request<any[]>('/anomalies'),

  // AI Copilot
  chatWithCopilot: (installation_id: string, message: string) =>
    request<any>('/assistant/chat', {
      method: 'POST',
      body: JSON.stringify({ installation_id, message }),
    }),
  getChatHistory: (id: string) => request<any[]>(`/assistant/history/${id}`),
};

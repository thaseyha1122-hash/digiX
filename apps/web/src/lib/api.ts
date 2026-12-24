import { DigiXApiClient } from '@digix/api-client';
import { useAppStore } from '../stores/useAppStore';

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || '/api/v1';

export const api = new DigiXApiClient({
  baseUrl: apiBaseUrl,
  getToken: () => useAppStore.getState().token,
});

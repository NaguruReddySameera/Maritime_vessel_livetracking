import api from './api';

export interface RealtimeVesselData {
  id: number;
  mmsi: string;
  name: string;
  type: string;
  status: string;
  flag_country: string;
  position: {
    latitude: number;
    longitude: number;
    speed: number;
    heading: number;
    course: number;
    updated_at: string;
  };
  destination?: string;
  eta?: string;
  is_tracked: boolean;
  last_update: string;
}

export interface RealtimeShipData {
  id: number;
  mmsi: string;
  name: string;
  type: string;
  callSign: string;
  country: string;
  status: string;
  tonnage: number;
  position: {
    lat: number;
    lng: number;
  };
  motion: {
    speed: number;
    heading: number;
    course: number;
  };
  voyage: {
    destination?: string;
    eta?: string;
  };
  lastUpdate: string;
}

export interface AnalystDataResponse {
  summary: {
    total_vessels: number;
    active_vessels: number;
    inactive_vessels: number;
    updated_last_24h: number;
  };
  status_breakdown: Array<{
    status: string;
    count: number;
  }>;
  type_breakdown: Array<{
    type: string;
    count: number;
  }>;
  movement: {
    underway: number;
    anchored: number;
    moored: number;
  };
  speed_analytics: {
    average: number;
    maximum: number;
    minimum: number;
  };
  geography: Array<{
    country: string;
    count: number;
  }>;
  voyage: {
    with_destination: number;
    without_destination: number;
  };
}

export interface FleetHealthStatus {
  fleet_status: {
    healthy: number;
    warning: number;
    critical: number;
    stale_data: number;
  };
  communication: {
    active: number;
    inactive: number;
  };
  total_vessels: number;
}

class RealtimeService {
  /**
   * Get real-time vessel data
   */
  async getRealtimeVessels(): Promise<RealtimeVesselData[]> {
    try {
      const response = await api.get('/vessels/realtime/vessels/');
      return response.data.data || [];
    } catch (error) {
      console.error('Error fetching realtime vessels:', error);
      return [];
    }
  }

  /**
   * Get real-time ships list
   */
  async getRealtimeShips(): Promise<RealtimeShipData[]> {
    try {
      const response = await api.get('/vessels/realtime/ships/');
      return response.data.data || [];
    } catch (error) {
      console.error('Error fetching realtime ships:', error);
      return [];
    }
  }

  /**
   * Get real-time analyst data
   */
  async getAnalystData(): Promise<AnalystDataResponse> {
    try {
      const response = await api.get('/vessels/realtime/analyst/');
      return response.data.data;
    } catch (error) {
      console.error('Error fetching analyst data:', error);
      throw error;
    }
  }

  /**
   * Get real-time notifications
   */
  async getRealtimeNotifications(): Promise<any> {
    try {
      const response = await api.get('/vessels/realtime/notifications/');
      return response.data.data;
    } catch (error) {
      console.error('Error fetching notifications:', error);
      return { notifications: [], unread_count: 0, by_type: {} };
    }
  }

  /**
   * Get vessel position stream
   */
  async getVesselPositionStream(vesselId?: number): Promise<any> {
    try {
      const url = vesselId 
        ? `/vessels/realtime/positions/?vessel_id=${vesselId}`
        : '/vessels/realtime/positions/';
      const response = await api.get(url);
      return response.data.data;
    } catch (error) {
      console.error('Error fetching position stream:', error);
      return {};
    }
  }

  /**
   * Get fleet health status
   */
  async getFleetHealth(): Promise<FleetHealthStatus> {
    try {
      const response = await api.get('/vessels/realtime/fleet-health/');
      return response.data.data;
    } catch (error) {
      console.error('Error fetching fleet health:', error);
      throw error;
    }
  }

  /**
   * Create a new notification (admin only)
   */
  async createNotification(notificationData: {
    type: 'alert' | 'warning' | 'info' | 'success';
    title: string;
    message: string;
    vessel_id?: number;
  }): Promise<any> {
    try {
      const response = await api.post('/notifications/', notificationData);
      return response.data;
    } catch (error) {
      console.error('Error creating notification:', error);
      throw error;
    }
  }
}

export default new RealtimeService();

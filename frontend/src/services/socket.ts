import { io, Socket } from 'socket.io-client';

let socket: Socket | null = null;

const SOCKET_URL = process.env.REACT_APP_SOCKET_URL || 'http://localhost:5000';

interface VesselUpdate {
  id: number;
  mmsi: string;
  name: string;
  type: string;
  status: string;
  position: {
    lat: number;
    lng: number;
    speed: number;
    heading: number;
    course: number;
  };
  destination: string;
  timestamp: string;
}

interface ShipUpdate {
  id: number;
  mmsi: string;
  name: string;
  type: string;
  country: string;
  status: string;
  position: {
    lat: number;
    lng: number;
  };
  motion: {
    speed: number;
    heading: number;
    course: number;
  };
  lastUpdate: string;
}

interface AnalystData {
  summary: {
    total_vessels: number;
    active_vessels: number;
    inactive_vessels: number;
    updated_last_24h?: number;
  };
  status_breakdown?: Array<{ status: string; count: number }>;
  type_breakdown?: Array<{ type: string; count: number }>;
  status?: Array<{ status: string; count: number }>;
  types?: Array<{ type: string; count: number }>;
  movement?: {
    underway: number;
    anchored: number;
    moored: number;
  };
  speed_analytics?: {
    average: number;
    maximum: number;
    minimum: number;
  };
  speed?: {
    average: number;
    max: number;
    min: number;
  };
  geography?: Array<{
    country: string;
    count: number;
  }>;
  voyage?: {
    with_destination: number;
    without_destination: number;
  };
}

interface HealthStatus {
  fleet_status: {
    healthy: number;
    warning: number;
    critical: number;
    stale: number;
  };
  communication: {
    active: number;
    inactive: number;
  };
  total: number;
}

export const connectSocket = (): Socket => {
  if (socket) return socket;
  
  socket = io(SOCKET_URL, {
    transports: ['websocket', 'polling'],
    reconnection: true,
    reconnectionDelay: 1000,
    reconnectionDelayMax: 5000,
    reconnectionAttempts: 5,
  });

  socket.on('connect', () => {
    console.log('Socket connected:', socket?.id);
  });

  socket.on('connect_error', (error: any) => {
    console.error('Socket connection error:', error);
  });

  socket.on('disconnect', () => {
    console.log('Socket disconnected');
  });

  return socket;
};

// Vessel Subscriptions
export const subscribeVessels = (callback?: (data: any) => void): void => {
  if (!socket) socket = connectSocket();
  
  socket!.emit('subscribe:vessels');
  
  if (callback) {
    socket!.on('vessel:update', callback);
  }
};

export const onVesselUpdate = (callback: (data: { success: boolean; data: VesselUpdate[] }) => void): void => {
  if (!socket) socket = connectSocket();
  socket!.on('vessel:update', callback);
};

export const onVesselPositionUpdated = (callback: (data: any) => void): void => {
  if (!socket) socket = connectSocket();
  socket!.on('vessel:position:updated', callback);
};

// Ships Subscriptions
export const subscribeShips = (callback?: (data: any) => void): void => {
  if (!socket) socket = connectSocket();
  
  socket!.emit('subscribe:ships');
  
  if (callback) {
    socket!.on('ships:update', callback);
  }
};

export const onShipsUpdate = (callback: (data: { success: boolean; data: ShipUpdate[] }) => void): void => {
  if (!socket) socket = connectSocket();
  socket!.on('ships:update', callback);
};

// Analyst Data Subscriptions
export const subscribeAnalyst = (callback?: (data: any) => void): void => {
  if (!socket) socket = connectSocket();
  
  socket!.emit('subscribe:analyst');
  
  if (callback) {
    socket!.on('analyst:update', callback);
  }
};

export const onAnalystUpdate = (callback: (data: { success: boolean; data: AnalystData }) => void): void => {
  if (!socket) socket = connectSocket();
  socket!.on('analyst:update', callback);
};

// Notifications Subscriptions
export const subscribeNotifications = (callback?: (data: any) => void): void => {
  if (!socket) socket = connectSocket();
  
  socket!.emit('subscribe:notifications');
  
  if (callback) {
    socket!.on('notifications:update', callback);
  }
};

export const onNotificationsUpdate = (callback: (data: any) => void): void => {
  if (!socket) socket = connectSocket();
  socket!.on('notifications:update', callback);
};

// Fleet Health Subscriptions
export const subscribeFleetHealth = (callback?: (data: any) => void): void => {
  if (!socket) socket = connectSocket();
  
  socket!.emit('subscribe:health');
  
  if (callback) {
    socket!.on('health:update', callback);
  }
};

export const onFleetHealthUpdate = (callback: (data: { success: boolean; data: HealthStatus }) => void): void => {
  if (!socket) socket = connectSocket();
  socket!.on('health:update', callback);
};

// Unsubscribe from channels
export const unsubscribeVessels = (): void => {
  if (!socket) return;
  socket.emit('unsubscribe', { channel: 'vessels' });
};

export const unsubscribeShips = (): void => {
  if (!socket) return;
  socket.emit('unsubscribe', { channel: 'ships' });
};

export const unsubscribeAnalyst = (): void => {
  if (!socket) return;
  socket.emit('unsubscribe', { channel: 'analyst' });
};

export const unsubscribeNotifications = (): void => {
  if (!socket) return;
  socket.emit('unsubscribe', { channel: 'notifications' });
};

export const unsubscribeFleetHealth = (): void => {
  if (!socket) return;
  socket.emit('unsubscribe', { channel: 'health' });
};

// Request specific vessel data
export const requestVesselData = (vesselId: number): void => {
  if (!socket) socket = connectSocket();
  socket!.emit('request:vessel', { vessel_id: vesselId });
};

export const onVesselPosition = (callback: (data: any) => void): void => {
  if (!socket) socket = connectSocket();
  socket!.on('vessel:position', callback);
};

// Disconnect socket
export const disconnectSocket = (): void => {
  if (!socket) return;
  socket.disconnect();
  socket = null;
};

// Check if socket is connected
export const isSocketConnected = (): boolean => {
  return socket?.connected || false;
};

// Get socket instance
export const getSocket = (): Socket | null => {
  return socket;
};


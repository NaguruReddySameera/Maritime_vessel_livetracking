import React, { useEffect, useState } from 'react';
import realtimeService from '../services/realtimeService';
import { subscribeNotifications, onNotificationsUpdate, disconnectSocket } from '../services/socket';
import './RealtimeNotifications.css';

interface NotificationData {
  id: number;
  type: 'alert' | 'warning' | 'info' | 'success';
  title: string;
  message: string;
  vessel_id?: number;
  vessel_name?: string;
  is_read: boolean;
  created_at: string;
  read_at?: string;
}

const RealtimeNotifications: React.FC = () => {
  const [notifications, setNotifications] = useState<NotificationData[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState<'all' | 'alert' | 'warning' | 'info' | 'success'>('all');

  useEffect(() => {
    loadNotifications();
    subscribeToNotifications();

    return () => {
      disconnectSocket();
    };
  }, []);

  const loadNotifications = async () => {
    try {
      setLoading(true);
      const data = await realtimeService.getRealtimeNotifications();
      if (data && data.notifications) {
        setNotifications(data.notifications);
        setUnreadCount(data.unread_count || 0);
      }
    } catch (error) {
      console.error('Error loading notifications:', error);
    } finally {
      setLoading(false);
    }
  };

  const subscribeToNotifications = () => {
    subscribeNotifications();
    onNotificationsUpdate((data) => {
      if (data.success && data.data) {
        setNotifications(data.data.notifications || []);
        setUnreadCount(data.data.unread_count || 0);
      }
    });
  };

  const filteredNotifications = notifications.filter(
    (n) => filter === 'all' || n.type === filter
  );

  const getNotificationIcon = (type: string) => {
    switch (type) {
      case 'alert':
        return '🚨';
      case 'warning':
        return '⚠️';
      case 'info':
        return 'ℹ️';
      case 'success':
        return '✅';
      default:
        return '📬';
    }
  };

  const getNotificationClass = (type: string) => {
    return `notification-item notification-${type}`;
  };

  const formatTime = (dateString: string) => {
    const date = new Date(dateString);
    const now = new Date();
    const diff = now.getTime() - date.getTime();
    const minutes = Math.floor(diff / 60000);
    const hours = Math.floor(diff / 3600000);
    const days = Math.floor(diff / 86400000);

    if (minutes < 1) return 'just now';
    if (minutes < 60) return `${minutes}m ago`;
    if (hours < 24) return `${hours}h ago`;
    if (days < 7) return `${days}d ago`;
    return date.toLocaleDateString();
  };

  if (loading) {
    return <div className="notifications-container loading">Loading notifications...</div>;
  }

  return (
    <div className="notifications-container">
      <div className="notifications-header">
        <h1>Real-time Notifications</h1>
        {unreadCount > 0 && <span className="unread-badge">{unreadCount} unread</span>}
      </div>

      <div className="notifications-filters">
        <button
          className={`filter-btn ${filter === 'all' ? 'active' : ''}`}
          onClick={() => setFilter('all')}
        >
          All
        </button>
        <button
          className={`filter-btn alert ${filter === 'alert' ? 'active' : ''}`}
          onClick={() => setFilter('alert')}
        >
          🚨 Alerts
        </button>
        <button
          className={`filter-btn warning ${filter === 'warning' ? 'active' : ''}`}
          onClick={() => setFilter('warning')}
        >
          ⚠️ Warnings
        </button>
        <button
          className={`filter-btn info ${filter === 'info' ? 'active' : ''}`}
          onClick={() => setFilter('info')}
        >
          ℹ️ Info
        </button>
        <button
          className={`filter-btn success ${filter === 'success' ? 'active' : ''}`}
          onClick={() => setFilter('success')}
        >
          ✅ Success
        </button>
      </div>

      <div className="notifications-list">
        {filteredNotifications.length > 0 ? (
          filteredNotifications.map((notification) => (
            <div key={notification.id} className={getNotificationClass(notification.type)}>
              <div className="notification-icon">
                {getNotificationIcon(notification.type)}
              </div>
              <div className="notification-content">
                <div className="notification-header">
                  <h3 className="notification-title">{notification.title}</h3>
                  <span className="notification-time">
                    {formatTime(notification.created_at)}
                  </span>
                </div>
                <p className="notification-message">{notification.message}</p>
                {notification.vessel_name && (
                  <span className="notification-vessel">
                    Vessel: {notification.vessel_name}
                  </span>
                )}
              </div>
              {!notification.is_read && (
                <div className="notification-unread-marker"></div>
              )}
            </div>
          ))
        ) : (
          <div className="no-notifications">
            <p>No {filter === 'all' ? '' : filter} notifications</p>
          </div>
        )}
      </div>

      <div className="notifications-stats">
        <div className="stat">
          <span className="stat-label">Total Notifications</span>
          <span className="stat-value">{notifications.length}</span>
        </div>
        <div className="stat">
          <span className="stat-label">Unread</span>
          <span className="stat-value unread">{unreadCount}</span>
        </div>
        <div className="stat">
          <span className="stat-label">Read</span>
          <span className="stat-value">{notifications.length - unreadCount}</span>
        </div>
      </div>
    </div>
  );
};

export default RealtimeNotifications;

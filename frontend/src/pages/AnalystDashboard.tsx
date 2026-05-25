import React, { useEffect, useState } from 'react';
import { LineChart, Line, BarChart, Bar, PieChart, Pie, Cell, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';
import realtimeService, { AnalystDataResponse } from '../services/realtimeService';
import { subscribeAnalyst, onAnalystUpdate, disconnectSocket } from '../services/socket';
import './AnalystDashboard.css';

interface AnalystStats {
  status: Array<{ status: string; count: number }>;
  types: Array<{ type: string; count: number }>;
  speed: {
    average: number;
    max: number;
    min: number;
  };
  summary: {
    total_vessels: number;
    active_vessels: number;
    inactive_vessels: number;
  };
}

const AnalystDashboard: React.FC = () => {
  const [analystData, setAnalystData] = useState<AnalystDataResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    loadAnalystData();
    subscribeToRealtime();

    return () => {
      disconnectSocket();
    };
  }, []);

  const loadAnalystData = async () => {
    try {
      setLoading(true);
      const data = await realtimeService.getAnalystData();
      setAnalystData(data);
      setError(null);
    } catch (err) {
      console.error('Error loading analyst data:', err);
      setError('Failed to load analyst data');
    } finally {
      setLoading(false);
    }
  };

  const subscribeToRealtime = () => {
    subscribeAnalyst();
    onAnalystUpdate((data) => {
      if (data.success && data.data) {
        // Map both possible formats to our expected format
        const speedData = (data.data.speed_analytics || data.data.speed || {}) as any;
        const mappedData: AnalystDataResponse = {
          summary: {
            ...data.data.summary,
            updated_last_24h: data.data.summary?.updated_last_24h || 0,
          },
          status_breakdown: data.data.status_breakdown || data.data.status || [],
          type_breakdown: data.data.type_breakdown || data.data.types || [],
          movement: data.data.movement || { underway: 0, anchored: 0, moored: 0 },
          speed_analytics: {
            average: speedData.average || 0,
            maximum: speedData.maximum || speedData.max || 0,
            minimum: speedData.minimum || speedData.min || 0,
          },
          geography: data.data.geography || [],
          voyage: data.data.voyage || { with_destination: 0, without_destination: 0 },
        };
        setAnalystData(mappedData);
      }
    });
  };

  if (loading) {
    return <div className="analyst-dashboard loading">Loading analyst data...</div>;
  }

  if (error) {
    return <div className="analyst-dashboard error">{error}</div>;
  }

  if (!analystData) {
    return <div className="analyst-dashboard">No data available</div>;
  }

  const COLORS = ['#0088FE', '#00C49F', '#FFBB28', '#FF8042', '#8884D8', '#82CA9D'];

  return (
    <div className="analyst-dashboard">
      <h1>Fleet Analytics Dashboard</h1>

      {/* Summary Cards */}
      <div className="summary-cards">
        <div className="card">
          <h3>Total Vessels</h3>
          <p className="metric">{analystData.summary.total_vessels}</p>
        </div>
        <div className="card active">
          <h3>Active Vessels</h3>
          <p className="metric">{analystData.summary.active_vessels}</p>
        </div>
        <div className="card inactive">
          <h3>Inactive Vessels</h3>
          <p className="metric">{analystData.summary.inactive_vessels}</p>
        </div>
        <div className="card">
          <h3>Updated Last 24h</h3>
          <p className="metric">{analystData.summary.updated_last_24h || 0}</p>
        </div>
      </div>

      {/* Speed Analytics */}
      <div className="analytics-section">
        <h2>Speed Analytics</h2>
        <div className="speed-metrics">
          <div className="metric-card">
            <span>Average Speed</span>
            <p>{analystData.speed_analytics.average} knots</p>
          </div>
          <div className="metric-card">
            <span>Maximum Speed</span>
            <p>{analystData.speed_analytics.maximum} knots</p>
          </div>
          <div className="metric-card">
            <span>Minimum Speed</span>
            <p>{analystData.speed_analytics.minimum} knots</p>
          </div>
        </div>
      </div>

      {/* Status Breakdown Chart */}
      <div className="chart-container">
        <h2>Vessel Status Distribution</h2>
        <ResponsiveContainer width="100%" height={300}>
          <BarChart data={analystData.status_breakdown}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="status" angle={-45} textAnchor="end" height={80} />
            <YAxis />
            <Tooltip />
            <Bar dataKey="count" fill="#8884d8" />
          </BarChart>
        </ResponsiveContainer>
      </div>

      {/* Vessel Type Distribution */}
      <div className="chart-container">
        <h2>Vessel Type Distribution</h2>
        <ResponsiveContainer width="100%" height={300}>
          <PieChart>
            <Pie
              data={analystData.type_breakdown}
              dataKey="count"
              nameKey="type"
              cx="50%"
              cy="50%"
              outerRadius={100}
              label
            >
              {analystData.type_breakdown.map((entry, index) => (
                <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
              ))}
            </Pie>
            <Tooltip />
            <Legend />
          </PieChart>
        </ResponsiveContainer>
      </div>

      {/* Movement Status */}
      <div className="movement-section">
        <h2>Fleet Movement Status</h2>
        <div className="movement-grid">
          <div className="movement-card underway">
            <h4>Underway</h4>
            <p className="count">{analystData.movement.underway}</p>
            <p className="percentage">
              {((analystData.movement.underway / analystData.summary.total_vessels) * 100).toFixed(1)}%
            </p>
          </div>
          <div className="movement-card anchored">
            <h4>At Anchor</h4>
            <p className="count">{analystData.movement.anchored}</p>
            <p className="percentage">
              {((analystData.movement.anchored / analystData.summary.total_vessels) * 100).toFixed(1)}%
            </p>
          </div>
          <div className="movement-card moored">
            <h4>Moored</h4>
            <p className="count">{analystData.movement.moored}</p>
            <p className="percentage">
              {((analystData.movement.moored / analystData.summary.total_vessels) * 100).toFixed(1)}%
            </p>
          </div>
        </div>
      </div>

      {/* Geographic Distribution */}
      <div className="chart-container">
        <h2>Top Flag Countries</h2>
        <ResponsiveContainer width="100%" height={300}>
          <BarChart data={analystData.geography.slice(0, 10)}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="country" angle={-45} textAnchor="end" height={80} />
            <YAxis />
            <Tooltip />
            <Bar dataKey="count" fill="#82ca9d" />
          </BarChart>
        </ResponsiveContainer>
      </div>

      {/* Voyage Information */}
      <div className="voyage-section">
        <h2>Voyage Information</h2>
        <div className="voyage-cards">
          <div className="card">
            <h4>With Destination Set</h4>
            <p className="metric">{analystData.voyage.with_destination}</p>
          </div>
          <div className="card">
            <h4>Without Destination</h4>
            <p className="metric">{analystData.voyage.without_destination}</p>
          </div>
        </div>
      </div>
    </div>
  );
};

export default AnalystDashboard;

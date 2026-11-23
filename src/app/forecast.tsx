import React, { useState, useEffect, useCallback, useMemo } from 'react';
import {
  View,
  Text,
  ScrollView,
  TouchableOpacity,
  StyleSheet,
  SafeAreaView,
  ActivityIndicator,
  RefreshControl,
  Dimensions,
} from 'react-native';
import { StatusBar } from 'expo-status-bar';
import { MaterialIcons } from '@expo/vector-icons';
import Svg, { Path, Line, Circle, Defs, LinearGradient, Stop, Rect, Text as SvgText, G } from 'react-native-svg';
import { useRouter } from 'expo-router';
import { colors, radii, spacing, typography } from '@/theme';
import { BottomNav } from '@/components/bottom-nav';
import { useAuth } from '@/context/auth-context';
import { api } from '@/services/api';

export type ForecastRange = '24h' | '7d' | '30d';

interface DataPoint {
  timestamp: string;
  time_label: string;
  predicted_power_kw: number;
  predicted_energy_kwh: number;
  lower_bound_p10_kw: number;
  upper_bound_p90_kw: number;
  temperature_c?: number;
  cloud_cover_percentage?: number;
  irradiance_w_m2?: number;
  dni_w_m2?: number;
  is_day?: number;
  condition?: string;
  data_source?: string;
}

interface ForecastSummary {
  total_energy_kwh: number;
  avg_daily_energy_kwh?: number;
  peak_power_kw: number;
  peak_timestamp?: string;
  min_power_kw?: number;
  avg_daylight_power_kw?: number;
  best_day?: string;
  best_day_energy_kwh?: number;
  lowest_day?: string;
  lowest_day_energy_kwh?: number;
  production_trend?: string;
  lower_bound_total_kwh: number;
  upper_bound_total_kwh: number;
  confidence_level: number;
}

interface ForecastResponse {
  installation_id: string;
  installation_name: string;
  capacity_kw: number;
  selected_range: ForecastRange;
  forecast_resolution: 'hourly' | 'daily';
  start_timestamp: string;
  end_timestamp: string;
  generated_at: string;
  data_source: string;
  total_data_points: number;
  data_points: DataPoint[];
  summary: ForecastSummary;
}

export default function ForecastScreen() {
  const router = useRouter();
  const { user } = useAuth();
  const installationId = user?.primary_installation_id || 'INST_PUD_001';

  const [selectedRange, setSelectedRange] = useState<ForecastRange>('24h');
  const [forecastData, setForecastData] = useState<ForecastResponse | null>(null);
  const [cache, setCache] = useState<Partial<Record<ForecastRange, ForecastResponse>>>({});
  const [loading, setLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [activePointIndex, setActivePointIndex] = useState<number | null>(null);

  // Fetch forecast for specified time-range
  const fetchForecast = useCallback(
    async (range: ForecastRange, forceRefresh = false) => {
      // Check cache if not forcing refresh
      if (!forceRefresh && cache[range]) {
        setForecastData(cache[range]!);
        setActivePointIndex(null);
        return;
      }

      if (!forceRefresh) setLoading(true);
      setErrorMsg(null);

      try {
        const res = await api.getForecastTimeline({
          installation_id: installationId,
          range: range,
          confidence_level: 0.90,
        });

        if (res && res.data_points) {
          setForecastData(res);
          setCache((prev) => ({ ...prev, [range]: res }));
          setActivePointIndex(null);
        } else {
          setErrorMsg('Received empty forecast payload from server.');
        }
      } catch (err: any) {
        console.warn(`[Forecast] Fetch failed for range ${range}:`, err);
        setErrorMsg(err.message || 'Failed to retrieve solar forecast.');
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [cache, installationId]
  );

  // Trigger API request whenever selectedRange changes
  useEffect(() => {
    fetchForecast(selectedRange);
  }, [selectedRange, fetchForecast]);

  const onPullRefresh = () => {
    setRefreshing(true);
    fetchForecast(selectedRange, true);
  };

  const handleRangeChange = (newRange: ForecastRange) => {
    if (newRange === selectedRange) return;
    setSelectedRange(newRange);
  };

  // Active point for interactive inspection (or default to peak)
  const activePoint = useMemo(() => {
    if (!forecastData?.data_points?.length) return null;
    if (activePointIndex !== null && forecastData.data_points[activePointIndex]) {
      return forecastData.data_points[activePointIndex];
    }
    // Default to the point with maximum power / energy
    let maxIdx = 0;
    let maxVal = -1;
    forecastData.data_points.forEach((p, idx) => {
      const v = selectedRange === '24h' ? p.predicted_power_kw : p.predicted_energy_kwh;
      if (v > maxVal) {
        maxVal = v;
        maxIdx = idx;
      }
    });
    return forecastData.data_points[maxIdx];
  }, [forecastData, activePointIndex, selectedRange]);

  // Compute dynamic SVG coordinates for generation chart
  const chartMetrics = useMemo(() => {
    if (!forecastData?.data_points?.length) {
      return { pathMain: '', pathBand: '', points: [], yMax: 5, yLabels: ['5', '3.5', '2', '0'] };
    }

    const points = forecastData.data_points;
    const isHourly = selectedRange === '24h';

    // Values to plot: power (kW) for 24h, energy (kWh) for 7d and 30d
    const rawVals = points.map((p) => (isHourly ? p.predicted_power_kw : p.predicted_energy_kwh));
    const rawUppers = points.map((p) => (isHourly ? p.upper_bound_p90_kw : p.upper_bound_p90_kw));
    const rawLowers = points.map((p) => (isHourly ? p.lower_bound_p10_kw : p.lower_bound_p10_kw));

    const maxVal = Math.max(...rawUppers, ...rawVals, 1.0);
    const yMax = Math.ceil(maxVal * 1.15);

    const W = 380;
    const H = 180;
    const padL = 36;
    const padR = 14;
    const padT = 24;
    const padB = 30;

    const plotW = W - padL - padR;
    const plotH = H - padT - padB;
    const n = points.length;

    const coords = points.map((p, i) => {
      const x = padL + (i / Math.max(1, n - 1)) * plotW;
      const val = isHourly ? p.predicted_power_kw : p.predicted_energy_kwh;
      const y = padT + plotH - (Math.max(0, val) / yMax) * plotH;
      const yUpper = padT + plotH - (Math.max(0, isHourly ? p.upper_bound_p90_kw : p.upper_bound_p90_kw) / yMax) * plotH;
      const yLower = padT + plotH - (Math.max(0, isHourly ? p.lower_bound_p10_kw : p.lower_bound_p10_kw) / yMax) * plotH;
      return { x, y, yUpper, yLower, p, index: i };
    });

    // Build main curve path
    let pathMain = `M ${coords[0].x},${coords[0].y}`;
    for (let i = 1; i < coords.length; i++) {
      const prev = coords[i - 1];
      const curr = coords[i];
      const cx = (prev.x + curr.x) / 2;
      pathMain += ` C ${cx},${prev.y} ${cx},${curr.y} ${curr.x},${curr.y}`;
    }

    // Build confidence envelope polygon path
    let pathBand = `M ${coords[0].x},${coords[0].yUpper}`;
    for (let i = 1; i < coords.length; i++) {
      const prev = coords[i - 1];
      const curr = coords[i];
      const cx = (prev.x + curr.x) / 2;
      pathBand += ` C ${cx},${prev.yUpper} ${cx},${curr.yUpper} ${curr.x},${curr.yUpper}`;
    }
    pathBand += ` L ${coords[coords.length - 1].x},${coords[coords.length - 1].yLower}`;
    for (let i = coords.length - 2; i >= 0; i--) {
      const next = coords[i + 1];
      const curr = coords[i];
      const cx = (next.x + curr.x) / 2;
      pathBand += ` C ${cx},${next.yLower} ${cx},${curr.yLower} ${curr.x},${curr.yLower}`;
    }
    pathBand += ' Z';

    // Area fill under main curve
    const pathArea = `${pathMain} L ${coords[coords.length - 1].x},${padT + plotH} L ${coords[0].x},${padT + plotH} Z`;

    const yLabels = [
      `${yMax}`,
      `${Math.round(yMax * 0.66 * 10) / 10}`,
      `${Math.round(yMax * 0.33 * 10) / 10}`,
      '0',
    ];

    return { pathMain, pathBand, pathArea, coords, yMax, yLabels };
  }, [forecastData, selectedRange]);

  const summary = forecastData?.summary;

  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar style="dark" />

      {/* Top Header */}
      <View style={styles.header}>
        <View style={styles.headerRow}>
          <View style={styles.headerLeft}>
            <TouchableOpacity
              style={styles.backButton}
              onPress={() => router.back()}
              activeOpacity={0.7}
            >
              <MaterialIcons name="arrow-back" size={22} color={colors.onSurface} />
            </TouchableOpacity>
            <View>
              <Text style={styles.headerTitle}>Solar Forecast</Text>
              <Text style={styles.headerSubtitle}>
                {forecastData?.installation_name || 'Plant Telemetry'}
              </Text>
            </View>
          </View>
          <TouchableOpacity
            style={styles.refreshBadge}
            onPress={() => fetchForecast(selectedRange, true)}
            activeOpacity={0.7}
            disabled={loading || refreshing}
          >
            {loading || refreshing ? (
              <ActivityIndicator size="small" color={colors.primary} />
            ) : (
              <>
                <MaterialIcons name="refresh" size={15} color={colors.primary} />
                <Text style={styles.refreshText}>Live Sync</Text>
              </>
            )}
          </TouchableOpacity>
        </View>

        {/* 3-Way Time Range Selector: 24h | 7d | 30d */}
        <View style={styles.toggleContainer}>
          <TouchableOpacity
            style={[styles.toggleBtn, selectedRange === '24h' && styles.toggleBtnActive]}
            onPress={() => handleRangeChange('24h')}
            activeOpacity={0.8}
          >
            <MaterialIcons
              name="schedule"
              size={15}
              color={selectedRange === '24h' ? colors.onPrimaryContainer : colors.onSurfaceVariant}
            />
            <Text
              style={[
                styles.toggleBtnText,
                selectedRange === '24h' && styles.toggleBtnTextActive,
              ]}
            >
              24 Hours
            </Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={[styles.toggleBtn, selectedRange === '7d' && styles.toggleBtnActive]}
            onPress={() => handleRangeChange('7d')}
            activeOpacity={0.8}
          >
            <MaterialIcons
              name="date-range"
              size={15}
              color={selectedRange === '7d' ? colors.onPrimaryContainer : colors.onSurfaceVariant}
            />
            <Text
              style={[
                styles.toggleBtnText,
                selectedRange === '7d' && styles.toggleBtnTextActive,
              ]}
            >
              7 Days
            </Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={[styles.toggleBtn, selectedRange === '30d' && styles.toggleBtnActive]}
            onPress={() => handleRangeChange('30d')}
            activeOpacity={0.8}
          >
            <MaterialIcons
              name="calendar-month"
              size={15}
              color={selectedRange === '30d' ? colors.onPrimaryContainer : colors.onSurfaceVariant}
            />
            <Text
              style={[
                styles.toggleBtnText,
                selectedRange === '30d' && styles.toggleBtnTextActive,
              ]}
            >
              30 Days
            </Text>
          </TouchableOpacity>
        </View>
      </View>

      <ScrollView
        style={styles.scrollArea}
        contentContainerStyle={styles.scrollContent}
        showsVerticalScrollIndicator={false}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onPullRefresh} colors={[colors.primary]} />}
      >
        {/* Error Notification Banner */}
        {errorMsg && (
          <View style={styles.errorBanner}>
            <MaterialIcons name="error-outline" size={18} color="#DC2626" />
            <Text style={styles.errorText}>{errorMsg}</Text>
          </View>
        )}

        {/* 1. Main Forecast Summary Card */}
        <View style={styles.card}>
          <View style={styles.cardTopRow}>
            <View style={styles.cardTopLeft}>
              <View style={styles.weatherIconSquare}>
                <MaterialIcons
                  name={selectedRange === '24h' ? 'wb-sunny' : 'calendar-today'}
                  size={18}
                  color={colors.primary}
                />
              </View>
              <View>
                <Text style={styles.dateText}>
                  {selectedRange === '24h'
                    ? 'Next 24 Hours • Hourly Resolution'
                    : selectedRange === '7d'
                    ? '7-Day Rolling Horizon • Daily Sums'
                    : '30-Day Monthly Outlook • Daily Sums'}
                </Text>
                <Text style={styles.weatherSubtext} numberOfLines={1}>
                  {forecastData?.data_source || 'XGBoost ML Pipeline'}
                </Text>
              </View>
            </View>
            <View style={styles.confidenceBadge}>
              <View style={styles.confidenceDot} />
              <Text style={styles.confidenceText}>
                {summary ? `${Math.round((summary.confidence_level || 0.9) * 100)}% Conformal` : '90% Conformal'}
              </Text>
            </View>
          </View>

          {/* Expected Energy Metric */}
          <View style={styles.generationMetricBlock}>
            <Text style={styles.expectedLabel}>
              {selectedRange === '24h'
                ? 'Predicted 24h Generation'
                : selectedRange === '7d'
                ? 'Total 7-Day Predicted Generation'
                : 'Total 30-Day Predicted Generation'}
            </Text>
            <View style={styles.generationValRow}>
              {loading ? (
                <ActivityIndicator size="small" color={colors.primary} style={{ marginRight: 10 }} />
              ) : (
                <Text style={styles.metricLargeNum}>
                  {summary ? summary.total_energy_kwh.toLocaleString() : '—'}
                </Text>
              )}
              <Text style={styles.metricLargeUnit}>kWh</Text>
              <View style={styles.mlPill}>
                <MaterialIcons name="psychology" size={13} color={colors.primary} />
                <Text style={styles.mlPillText}>ML Model</Text>
              </View>
            </View>
          </View>

          {/* Uncertainty Range [P10, P90] */}
          <View style={styles.boundsRow}>
            <View style={styles.boundItem}>
              <Text style={styles.boundLabel}>P10 Lower Bound:</Text>
              <Text style={styles.boundValue}>
                {summary ? `${summary.lower_bound_total_kwh.toLocaleString()} kWh` : '—'}
              </Text>
            </View>
            <View style={styles.boundDivider} />
            <View style={styles.boundItem}>
              <Text style={styles.boundLabel}>P90 Upper Bound:</Text>
              <Text style={styles.boundValue}>
                {summary ? `${summary.upper_bound_total_kwh.toLocaleString()} kWh` : '—'}
              </Text>
            </View>
          </View>

          {/* Period Secondary Metrics Row */}
          <View style={styles.periodStatsGrid}>
            <View style={styles.periodStatBox}>
              <Text style={styles.periodStatLabel}>Peak Generation</Text>
              <Text style={styles.periodStatValue}>
                {summary ? `${summary.peak_power_kw} kW` : '—'}
              </Text>
              <Text style={styles.periodStatSub}>
                {summary?.peak_timestamp ? `@ ${summary.peak_timestamp}` : 'Max plant rate'}
              </Text>
            </View>

            {selectedRange !== '24h' ? (
              <View style={styles.periodStatBox}>
                <Text style={styles.periodStatLabel}>Daily Average</Text>
                <Text style={styles.periodStatValue}>
                  {summary?.avg_daily_energy_kwh ? `${summary.avg_daily_energy_kwh} kWh` : '—'}
                </Text>
                <Text style={styles.periodStatSub}>Per 24h cycle</Text>
              </View>
            ) : (
              <View style={styles.periodStatBox}>
                <Text style={styles.periodStatLabel}>Avg Daylight Rate</Text>
                <Text style={styles.periodStatValue}>
                  {summary?.avg_daylight_power_kw ? `${summary.avg_daylight_power_kw} kW` : '—'}
                </Text>
                <Text style={styles.periodStatSub}>06:00 – 18:00</Text>
              </View>
            )}

            {selectedRange === '30d' && summary?.production_trend && (
              <View style={styles.periodStatBox}>
                <Text style={styles.periodStatLabel}>Monthly Trajectory</Text>
                <Text style={[styles.periodStatValue, { color: colors.primary }]}>
                  {summary.production_trend}
                </Text>
                <Text style={styles.periodStatSub}>Climatology trend</Text>
              </View>
            )}
          </View>

          {/* Model Tag */}
          <View style={styles.modelTagRow}>
            <MaterialIcons name="model-training" size={14} color={colors.primary} />
            <Text style={styles.modelTagText} numberOfLines={1}>
              {selectedRange === '24h'
                ? 'XGBoost Regressor (Test R²=0.9980) • 24 Hourly Steps'
                : selectedRange === '7d'
                ? 'XGBoost Daily Aggregate • 7 Distinct Days (168h Ingested)'
                : 'XGBoost + Solar Climatology • 30 Calendar Days (720h Ingested)'}
            </Text>
          </View>
        </View>

        {/* 2. Dynamic Solar Generation Chart */}
        <View style={styles.card}>
          <View style={styles.chartTitleRow}>
            <View>
              <Text style={styles.cardHeaderTitle}>
                {selectedRange === '24h'
                  ? '24h Daylight Generation Curve'
                  : selectedRange === '7d'
                  ? '7-Day Daily Production Profile'
                  : '30-Day Monthly Production Trajectory'}
              </Text>
              <Text style={styles.chartSubtitle}>
                {selectedRange === '24h'
                  ? 'Instantaneous Output (kW) with Conformal Envelope'
                  : selectedRange === '7d'
                  ? 'Daily Aggregated Generation (kWh/day) & Peak Power'
                  : '30 Daily Yields (kWh) with Weather Transitions'}
              </Text>
            </View>
            <View style={styles.peakTag}>
              <Text style={styles.peakTagText}>
                {selectedRange === '24h'
                  ? `Peak ${summary?.peak_power_kw || 0} kW`
                  : `Total ${summary?.total_energy_kwh || 0} kWh`}
              </Text>
            </View>
          </View>

          {/* Interactive Inspection Banner */}
          {activePoint && (
            <View style={styles.activeInspectBanner}>
              <View style={styles.activeInspectRow}>
                <Text style={styles.activeInspectTime}>{activePoint.time_label}:</Text>
                <Text style={styles.activeInspectVal}>
                  {selectedRange === '24h'
                    ? `${activePoint.predicted_power_kw} kW (${activePoint.predicted_energy_kwh} kWh)`
                    : `${activePoint.predicted_energy_kwh} kWh (Peak ${activePoint.predicted_power_kw} kW)`}
                </Text>
                <Text style={styles.activeInspectBounds}>
                  [{activePoint.lower_bound_p10_kw} – {activePoint.upper_bound_p90_kw}]
                </Text>
              </View>
              {activePoint.condition && (
                <Text style={styles.activeInspectCond}>
                  {activePoint.condition} • {activePoint.temperature_c}°C • Clouds: {activePoint.cloud_cover_percentage}%
                </Text>
              )}
            </View>
          )}

          {/* Dynamic SVG Vector Chart */}
          <View style={styles.svgWrapper}>
            {loading && !forecastData ? (
              <View style={styles.chartLoadingBox}>
                <ActivityIndicator size="large" color={colors.primary} />
                <Text style={styles.chartLoadingText}>Synthesizing ML Forecast...</Text>
              </View>
            ) : (
              <Svg width="100%" height={180} viewBox="0 0 380 180">
                <Defs>
                  <LinearGradient id="confBandGradient" x1="0" y1="0" x2="0" y2="1">
                    <Stop offset="0" stopColor={colors.success} stopOpacity="0.4" />
                    <Stop offset="1" stopColor={colors.success} stopOpacity="0.08" />
                  </LinearGradient>
                  <LinearGradient id="chartAreaGradient" x1="0" y1="0" x2="0" y2="1">
                    <Stop offset="0" stopColor={colors.primary} stopOpacity="0.25" />
                    <Stop offset="1" stopColor={colors.primary} stopOpacity="0.0" />
                  </LinearGradient>
                </Defs>

                {/* Horizontal Grid Lines */}
                <Line x1="36" y1="24" x2="366" y2="24" stroke="#e4f1ea" strokeDasharray="3 3" strokeWidth="1" />
                <Line x1="36" y1="67" x2="366" y2="67" stroke="#e4f1ea" strokeDasharray="3 3" strokeWidth="1" />
                <Line x1="36" y1="110" x2="366" y2="110" stroke="#e4f1ea" strokeDasharray="3 3" strokeWidth="1" />
                <Line x1="36" y1="150" x2="366" y2="150" stroke="#cbdcd3" strokeWidth="1.2" />

                {/* Y-Axis Units & Labels */}
                <SvgText x="30" y="27" fill={colors.outline} fontSize="8" textAnchor="end">
                  {chartMetrics.yLabels[0]}
                  {selectedRange === '24h' ? 'kW' : 'kWh'}
                </SvgText>
                <SvgText x="30" y="70" fill={colors.outline} fontSize="8" textAnchor="end">
                  {chartMetrics.yLabels[1]}
                </SvgText>
                <SvgText x="30" y="113" fill={colors.outline} fontSize="8" textAnchor="end">
                  {chartMetrics.yLabels[2]}
                </SvgText>
                <SvgText x="30" y="153" fill={colors.outline} fontSize="8" textAnchor="end">
                  0
                </SvgText>

                {/* Conformal Uncertainty Band */}
                {chartMetrics.pathBand ? (
                  <Path d={chartMetrics.pathBand} fill="url(#confBandGradient)" />
                ) : null}

                {/* Area Gradient under curve */}
                {chartMetrics.pathArea ? (
                  <Path d={chartMetrics.pathArea} fill="url(#chartAreaGradient)" />
                ) : null}

                {/* Main Predicted Curve */}
                {chartMetrics.pathMain ? (
                  <Path
                    d={chartMetrics.pathMain}
                    fill="none"
                    stroke={colors.primary}
                    strokeWidth="2.8"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                ) : null}

                {/* Data Point Markers (tappable / interactive) */}
                {chartMetrics.coords?.map((c, i) => {
                  const isHourly = selectedRange === '24h';
                  const is30d = selectedRange === '30d';
                  const isSelected = activePointIndex === i;

                  // Render points: all points for 7d, daylight points for 24h, sparse for 30d
                  const shouldRenderCircle =
                    !is30d || i % 3 === 0 || i === chartMetrics.coords.length - 1 || isSelected;

                  if (!shouldRenderCircle) return null;

                  return (
                    <G key={`pt-${i}`} onPress={() => setActivePointIndex(i)}>
                      {isSelected && (
                        <Line
                          x1={c.x}
                          y1="24"
                          x2={c.x}
                          y2="150"
                          stroke={colors.primary}
                          strokeWidth="1.2"
                          strokeDasharray="2 2"
                        />
                      )}
                      <Circle
                        cx={c.x}
                        cy={c.y}
                        r={isSelected ? 5.5 : isHourly ? 2.8 : 4.0}
                        fill={isSelected ? colors.primaryContainer : colors.primary}
                        stroke="#FFFFFF"
                        strokeWidth={isSelected ? 2 : 1.5}
                      />
                    </G>
                  );
                })}

                {/* X-Axis Time / Date Labels */}
                {(() => {
                  const coords = chartMetrics.coords;
                  if (selectedRange === '24h' && coords && coords.length >= 24) {
                    return (
                      <>
                        <SvgText x={coords[0].x} y="165" fill={colors.outline} fontSize="8.5" textAnchor="middle">
                          {coords[0].p.time_label}
                        </SvgText>
                        <SvgText x={coords[6].x} y="165" fill={colors.outline} fontSize="8.5" textAnchor="middle">
                          {coords[6].p.time_label}
                        </SvgText>
                        <SvgText x={coords[12].x} y="165" fill={colors.primary} fontSize="9" fontWeight="700" textAnchor="middle">
                          {coords[12].p.time_label}
                        </SvgText>
                        <SvgText x={coords[18].x} y="165" fill={colors.outline} fontSize="8.5" textAnchor="middle">
                          {coords[18].p.time_label}
                        </SvgText>
                        <SvgText x={coords[23].x} y="165" fill={colors.outline} fontSize="8.5" textAnchor="middle">
                          {coords[23].p.time_label}
                        </SvgText>
                      </>
                    );
                  }
                  return null;
                })()}

                {selectedRange === '7d' &&
                  chartMetrics.coords?.map((c, idx) => (
                    <SvgText
                      key={`xl-7d-${idx}`}
                      x={c.x}
                      y="165"
                      fill={activePointIndex === idx ? colors.primary : colors.outline}
                      fontSize="8"
                      fontWeight={activePointIndex === idx ? '700' : '500'}
                      textAnchor="middle"
                    >
                      {c.p.time_label.split(' ')[0]}
                    </SvgText>
                  ))}

                {selectedRange === '30d' &&
                  chartMetrics.coords?.map((c, idx) => {
                    if (idx % 6 !== 0 && idx !== chartMetrics.coords.length - 1) return null;
                    return (
                      <SvgText
                        key={`xl-30d-${idx}`}
                        x={c.x}
                        y="165"
                        fill={colors.outline}
                        fontSize="8"
                        textAnchor="middle"
                      >
                        {c.p.time_label}
                      </SvgText>
                    );
                  })}
              </Svg>
            )}
          </View>

          {/* Chart Legend */}
          <View style={styles.chartLegend}>
            <View style={styles.chartLegendItem}>
              <View style={[styles.legendBar, { backgroundColor: colors.primary }]} />
              <Text style={styles.legendLabel}>
                {selectedRange === '24h' ? 'Predicted Power (kW)' : 'Predicted Energy (kWh)'}
              </Text>
            </View>
            <View style={styles.chartLegendItem}>
              <View style={styles.legendBandBox} />
              <Text style={styles.legendLabel}>Conformal Envelope [P10–P90]</Text>
            </View>
          </View>
        </View>

        {/* 3. Environmental Drivers Telemetry */}
        <View style={styles.sectionBlock}>
          <View style={styles.sectionHeaderRow}>
            <Text style={styles.cardHeaderTitle}>Environmental Drivers</Text>
            <View style={styles.liveTelemetryTag}>
              <MaterialIcons name="satellite-alt" size={13} color={colors.primary} />
              <Text style={styles.liveTelemetryText}>
                {selectedRange === '24h'
                  ? 'Live NWP Irradiance'
                  : selectedRange === '7d'
                  ? '7-Day Synoptic Weather'
                  : 'NWP + Climatology Inputs'}
              </Text>
            </View>
          </View>

          <View style={styles.driversGrid}>
            <View style={styles.driverCard}>
              <View style={styles.driverIconBox}>
                <MaterialIcons name="wb-sunny" size={17} color={colors.primary} />
              </View>
              <Text style={styles.driverLabel}>Solar Irradiance</Text>
              <Text style={styles.driverValue}>
                {activePoint?.irradiance_w_m2 ? `${Math.round(activePoint.irradiance_w_m2)}` : '850'}
              </Text>
              <Text style={styles.driverSub}>W/m² (GHI peak)</Text>
              <View style={styles.driverBadge}>
                <MaterialIcons name="trending-up" size={12} color={colors.primary} />
                <Text style={styles.driverBadgeText}>
                  {activePoint?.dni_w_m2 ? `DNI: ${Math.round(activePoint.dni_w_m2)}` : 'Optimal'}
                </Text>
              </View>
            </View>

            <View style={styles.driverCard}>
              <View style={styles.driverIconBox}>
                <MaterialIcons name="device-thermostat" size={17} color={colors.secondary} />
              </View>
              <Text style={styles.driverLabel}>Temperature</Text>
              <Text style={styles.driverValue}>
                {activePoint?.temperature_c ? `${activePoint.temperature_c}°C` : '29.5°C'}
              </Text>
              <Text style={styles.driverSub}>Ambient telemetry</Text>
              <View style={[styles.driverBadge, { backgroundColor: colors.surfaceContainer }]}>
                <MaterialIcons name="thermostat" size={12} color={colors.onSurfaceVariant} />
                <Text style={[styles.driverBadgeText, { color: colors.onSurfaceVariant }]}>Normal</Text>
              </View>
            </View>

            <View style={styles.driverCard}>
              <View style={styles.driverIconBox}>
                <MaterialIcons name="cloud" size={17} color={colors.primary} />
              </View>
              <Text style={styles.driverLabel}>Cloud Cover</Text>
              <Text style={styles.driverValue}>
                {activePoint?.cloud_cover_percentage !== undefined
                  ? `${Math.round(activePoint.cloud_cover_percentage)}%`
                  : '18%'}
              </Text>
              <Text style={styles.driverSub}>{activePoint?.condition || 'Clear Sky'}</Text>
              <View style={[styles.driverBadge, { backgroundColor: colors.surfaceContainer }]}>
                <MaterialIcons name="filter-drama" size={12} color={colors.onSurfaceVariant} />
                <Text style={[styles.driverBadgeText, { color: colors.onSurfaceVariant }]}>Scattered</Text>
              </View>
            </View>
          </View>
        </View>

        {/* 4. Detailed Period Breakdown / Outlook */}
        <View style={styles.card}>
          <View style={styles.sectionHeaderRow}>
            <View style={styles.outlookTitleRow}>
              <MaterialIcons
                name={selectedRange === '24h' ? 'timer' : 'calendar-view-day'}
                size={18}
                color={colors.primary}
              />
              <Text style={styles.cardHeaderTitle}>
                {selectedRange === '24h'
                  ? '24-Hour Diurnal Checkpoints'
                  : selectedRange === '7d'
                  ? '7-Day Calendar Breakdown'
                  : '30-Day Production Trajectory'}
              </Text>
            </View>
            <Text style={styles.breakdownText}>
              {forecastData?.data_points?.length || 0} Points
            </Text>
          </View>

          {/* Breakdown Items List */}
          <View style={styles.outlookList}>
            {forecastData?.data_points?.slice(0, selectedRange === '30d' ? 10 : 7).map((p, idx, arr) => (
              <TouchableOpacity
                key={`breakdown-${idx}`}
                style={[
                  styles.outlookItem,
                  idx === arr.length - 1 && { borderBottomWidth: 0 },
                  activePointIndex === idx && styles.outlookItemActive,
                ]}
                onPress={() => setActivePointIndex(idx)}
                activeOpacity={0.7}
              >
                <View style={styles.outlookLeft}>
                  <View
                    style={[
                      styles.outlookIconBox,
                      (p.cloud_cover_percentage || 0) > 60 && { backgroundColor: colors.surfaceContainer },
                    ]}
                  >
                    <MaterialIcons
                      name={(p.cloud_cover_percentage || 0) > 60 ? 'cloud' : 'wb-sunny'}
                      size={18}
                      color={(p.cloud_cover_percentage || 0) > 60 ? colors.onSurfaceVariant : colors.primary}
                    />
                  </View>
                  <View>
                    <Text style={styles.outlookDayTitle}>{p.time_label}</Text>
                    <Text style={styles.outlookDaySub}>
                      {p.condition || 'Clear Sky'} • Temp: {p.temperature_c}°C
                    </Text>
                  </View>
                </View>
                <View style={styles.outlookRight}>
                  <Text style={styles.outlookEnergy}>
                    {selectedRange === '24h'
                      ? `${p.predicted_power_kw} kW`
                      : `${p.predicted_energy_kwh} kWh`}
                  </Text>
                  <Text style={styles.outlookReliability}>
                    [{p.lower_bound_p10_kw} – {p.upper_bound_p90_kw}]
                  </Text>
                </View>
              </TouchableOpacity>
            ))}
          </View>

          {selectedRange === '30d' && (forecastData?.data_points?.length || 0) > 10 && (
            <View style={styles.monthlyFooter}>
              <MaterialIcons name="info-outline" size={14} color={colors.outline} />
              <Text style={styles.monthlyFooterText}>
                Showing first 10 days of 30. Tap any point on the chart above to inspect any date.
              </Text>
            </View>
          )}
        </View>

        {/* Data Provenance & Methodology Badge */}
        <View style={styles.provenanceCard}>
          <MaterialIcons name="verified" size={16} color={colors.primary} />
          <View style={{ flex: 1 }}>
            <Text style={styles.provenanceTitle}>Forecasting Architecture & Data Provenance</Text>
            <Text style={styles.provenanceText}>
              {selectedRange === '24h'
                ? 'Hourly solar forecasts generated via XGBoost machine learning model trained on rooftop irradiance telemetry, calibrated with Split Conformal Prediction for P10-P90 bounds.'
                : selectedRange === '7d'
                ? '7-Day daily energy sums aggregated from 168 individual hourly NWP weather inputs and XGBoost ML inferences. No repeated days.'
                : '30-Day forecast utilizes Open-Meteo NWP for Days 1–14, combined with regional clear-sky astronomical geometry and climatological solar irradiance for Days 15–30.'}
            </Text>
          </View>
        </View>
      </ScrollView>

      {/* Persistent Bottom Navigation Bar */}
      <BottomNav />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: colors.background,
  },
  header: {
    backgroundColor: colors.surfaceContainerLowest,
    paddingHorizontal: spacing.md,
    paddingTop: spacing.sm,
    paddingBottom: spacing.sm,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
    gap: spacing.sm,
  },
  headerRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  headerLeft: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  backButton: {
    width: 36,
    height: 36,
    borderRadius: radii.md,
    alignItems: 'center',
    justifyContent: 'center',
  },
  headerTitle: {
    fontSize: typography.headlineMD.fontSize,
    fontWeight: '700',
    color: colors.onSurface,
  },
  headerSubtitle: {
    fontSize: typography.labelSM.fontSize,
    color: colors.onSurfaceVariant,
    marginTop: -2,
  },
  refreshBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: colors.surfaceContainerLow,
    paddingHorizontal: 8,
    paddingVertical: 5,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.border,
  },
  refreshText: {
    fontSize: typography.labelSM.fontSize,
    color: colors.primary,
    fontWeight: '600',
  },
  toggleContainer: {
    flexDirection: 'row',
    backgroundColor: colors.surfaceContainer,
    borderRadius: radii.lg,
    padding: 3,
    gap: 4,
  },
  toggleBtn: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 7,
    borderRadius: radii.md,
    gap: 4,
  },
  toggleBtnActive: {
    backgroundColor: colors.primary,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
  },
  toggleBtnText: {
    fontSize: 12,
    fontWeight: '600',
    color: colors.onSurfaceVariant,
  },
  toggleBtnTextActive: {
    color: '#FFFFFF',
    fontWeight: '700',
  },
  scrollArea: {
    flex: 1,
  },
  scrollContent: {
    padding: spacing.md,
    gap: spacing.md,
    paddingBottom: 90,
  },
  errorBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: '#FEE2E2',
    padding: 10,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: '#FCA5A5',
  },
  errorText: {
    fontSize: 12,
    color: '#B91C1C',
    flex: 1,
    fontWeight: '500',
  },
  card: {
    backgroundColor: colors.surfaceContainerLowest,
    borderRadius: radii.xl,
    padding: spacing.md,
    borderWidth: 1,
    borderColor: colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.04,
    shadowRadius: 6,
    elevation: 2,
  },
  cardTopRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: spacing.md,
  },
  cardTopLeft: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    flex: 1,
  },
  weatherIconSquare: {
    width: 36,
    height: 36,
    borderRadius: radii.md,
    backgroundColor: colors.surfaceContainerLow,
    alignItems: 'center',
    justifyContent: 'center',
  },
  dateText: {
    fontSize: typography.bodySM.fontSize,
    fontWeight: '700',
    color: colors.onSurface,
  },
  weatherSubtext: {
    fontSize: typography.labelSM.fontSize,
    color: colors.onSurfaceVariant,
  },
  confidenceBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    backgroundColor: colors.surfaceContainerLow,
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: radii.sm,
  },
  confidenceDot: {
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: colors.primary,
  },
  confidenceText: {
    fontSize: 11,
    fontWeight: '600',
    color: colors.primary,
  },
  generationMetricBlock: {
    marginBottom: spacing.md,
  },
  expectedLabel: {
    fontSize: typography.bodySM.fontSize,
    color: colors.onSurfaceVariant,
    marginBottom: 4,
  },
  generationValRow: {
    flexDirection: 'row',
    alignItems: 'baseline',
    gap: 6,
  },
  metricLargeNum: {
    fontSize: 34,
    fontWeight: '800',
    color: colors.onSurface,
  },
  metricLargeUnit: {
    fontSize: 18,
    fontWeight: '600',
    color: colors.onSurfaceVariant,
  },
  mlPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 3,
    backgroundColor: colors.surfaceContainerLow,
    paddingHorizontal: 7,
    paddingVertical: 3,
    borderRadius: radii.sm,
    marginLeft: 6,
  },
  mlPillText: {
    fontSize: 11,
    fontWeight: '600',
    color: colors.primary,
  },
  boundsRow: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.background,
    borderRadius: radii.md,
    padding: spacing.sm,
    marginBottom: spacing.md,
  },
  boundItem: {
    flex: 1,
    alignItems: 'center',
  },
  boundDivider: {
    width: 1,
    height: 24,
    backgroundColor: colors.border,
  },
  boundLabel: {
    fontSize: 11,
    color: colors.onSurfaceVariant,
  },
  boundValue: {
    fontSize: 13,
    fontWeight: '700',
    color: colors.onSurface,
    marginTop: 2,
  },
  periodStatsGrid: {
    flexDirection: 'row',
    gap: spacing.sm,
    marginBottom: spacing.md,
  },
  periodStatBox: {
    flex: 1,
    backgroundColor: colors.surfaceContainerLowest,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radii.md,
    padding: spacing.sm,
  },
  periodStatLabel: {
    fontSize: 11,
    color: colors.onSurfaceVariant,
  },
  periodStatValue: {
    fontSize: 15,
    fontWeight: '700',
    color: colors.onSurface,
    marginTop: 2,
  },
  periodStatSub: {
    fontSize: 10,
    color: colors.outline,
    marginTop: 1,
  },
  modelTagRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingTop: spacing.xs,
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
  modelTagText: {
    fontSize: 11,
    color: colors.onSurfaceVariant,
    flex: 1,
  },
  chartTitleRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    marginBottom: spacing.sm,
  },
  cardHeaderTitle: {
    fontSize: typography.bodyLG.fontSize,
    fontWeight: '700',
    color: colors.onSurface,
  },
  chartSubtitle: {
    fontSize: typography.labelSM.fontSize,
    color: colors.onSurfaceVariant,
    marginTop: 1,
  },
  peakTag: {
    backgroundColor: colors.surfaceContainerLow,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: radii.sm,
  },
  peakTagText: {
    fontSize: 11,
    fontWeight: '600',
    color: colors.primary,
  },
  activeInspectBanner: {
    backgroundColor: colors.surfaceContainerLow,
    padding: 8,
    borderRadius: radii.md,
    marginBottom: spacing.sm,
    borderWidth: 1,
    borderColor: colors.border,
  },
  activeInspectRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  activeInspectTime: {
    fontSize: 12,
    fontWeight: '700',
    color: colors.primary,
  },
  activeInspectVal: {
    fontSize: 12,
    fontWeight: '700',
    color: colors.onSurface,
  },
  activeInspectBounds: {
    fontSize: 11,
    color: colors.outline,
  },
  activeInspectCond: {
    fontSize: 11,
    color: colors.onSurfaceVariant,
    marginTop: 2,
  },
  svgWrapper: {
    height: 180,
    marginVertical: spacing.xs,
    justifyContent: 'center',
  },
  chartLoadingBox: {
    alignItems: 'center',
    justifyContent: 'center',
    height: 180,
    gap: spacing.sm,
  },
  chartLoadingText: {
    fontSize: 12,
    color: colors.onSurfaceVariant,
  },
  chartLegend: {
    flexDirection: 'row',
    justifyContent: 'center',
    alignItems: 'center',
    gap: spacing.md,
    marginTop: spacing.xs,
    paddingTop: spacing.xs,
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
  chartLegendItem: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
  },
  legendBar: {
    width: 14,
    height: 3,
    borderRadius: 1,
  },
  legendBandBox: {
    width: 12,
    height: 10,
    borderRadius: 2,
    backgroundColor: colors.success,
    opacity: 0.5,
  },
  legendLabel: {
    fontSize: 11,
    color: colors.onSurfaceVariant,
  },
  sectionBlock: {
    gap: spacing.sm,
  },
  sectionHeaderRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  liveTelemetryTag: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  liveTelemetryText: {
    fontSize: 11,
    color: colors.primary,
    fontWeight: '600',
  },
  driversGrid: {
    flexDirection: 'row',
    gap: spacing.sm,
  },
  driverCard: {
    flex: 1,
    backgroundColor: colors.surfaceContainerLowest,
    borderRadius: radii.lg,
    padding: spacing.sm,
    borderWidth: 1,
    borderColor: colors.border,
    alignItems: 'flex-start',
  },
  driverIconBox: {
    width: 28,
    height: 28,
    borderRadius: radii.md,
    backgroundColor: colors.surfaceContainerLow,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 6,
  },
  driverLabel: {
    fontSize: 11,
    color: colors.onSurfaceVariant,
    fontWeight: '500',
  },
  driverValue: {
    fontSize: 16,
    fontWeight: '700',
    color: colors.onSurface,
    marginTop: 2,
  },
  driverSub: {
    fontSize: 10,
    color: colors.outline,
    marginTop: 1,
    marginBottom: 6,
  },
  driverBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 2,
    backgroundColor: colors.surfaceContainerLow,
    paddingHorizontal: 5,
    paddingVertical: 2,
    borderRadius: radii.sm,
  },
  driverBadgeText: {
    fontSize: 9.5,
    color: colors.primary,
    fontWeight: '600',
  },
  outlookTitleRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  breakdownText: {
    fontSize: 11,
    color: colors.onSurfaceVariant,
    fontWeight: '600',
  },
  outlookList: {
    marginTop: spacing.sm,
  },
  outlookItem: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  outlookItemActive: {
    backgroundColor: colors.surfaceContainerLow,
    marginHorizontal: -8,
    paddingHorizontal: 8,
    borderRadius: radii.md,
  },
  outlookLeft: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    flex: 1,
  },
  outlookIconBox: {
    width: 32,
    height: 32,
    borderRadius: radii.md,
    backgroundColor: colors.surfaceContainerLow,
    alignItems: 'center',
    justifyContent: 'center',
  },
  outlookDayTitle: {
    fontSize: typography.bodySM.fontSize,
    fontWeight: '700',
    color: colors.onSurface,
  },
  outlookDaySub: {
    fontSize: 11,
    color: colors.onSurfaceVariant,
  },
  outlookRight: {
    alignItems: 'flex-end',
  },
  outlookEnergy: {
    fontSize: typography.bodyMD.fontSize,
    fontWeight: '700',
    color: colors.primary,
  },
  outlookReliability: {
    fontSize: 10,
    color: colors.outline,
    marginTop: 1,
  },
  monthlyFooter: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    marginTop: spacing.sm,
    paddingTop: spacing.xs,
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
  monthlyFooterText: {
    fontSize: 11,
    color: colors.outline,
    flex: 1,
  },
  provenanceCard: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: spacing.sm,
    backgroundColor: colors.surfaceContainerLow,
    borderRadius: radii.lg,
    padding: spacing.md,
    borderWidth: 1,
    borderColor: colors.border,
  },
  provenanceTitle: {
    fontSize: 12,
    fontWeight: '700',
    color: colors.onSurface,
    marginBottom: 3,
  },
  provenanceText: {
    fontSize: 11,
    color: colors.onSurfaceVariant,
    lineHeight: 15,
  },
});

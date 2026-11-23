import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  ScrollView,
  TouchableOpacity,
  StyleSheet,
  SafeAreaView,
  ActivityIndicator,
  Modal,
} from 'react-native';
import { StatusBar } from 'expo-status-bar';
import { MaterialIcons } from '@expo/vector-icons';
import Svg, { Path, Line, Circle, Defs, LinearGradient, Stop, Text as SvgText } from 'react-native-svg';
import { useRouter } from 'expo-router';
import { colors, radii, spacing, typography } from '@/theme';
import { BottomNav } from '@/components/bottom-nav';
import { useAuth } from '@/context/auth-context';
import { api } from '@/services/api';
import { detectDeviceLocation, LocationInfo, PRESET_SOLAR_HUBS } from '@/services/location';

export default function DashboardScreen() {
  const router = useRouter();
  const { user } = useAuth();

  const [location, setLocation] = useState<LocationInfo>(PRESET_SOLAR_HUBS[0]);
  const [detectingLoc, setDetectingLoc] = useState(false);
  const [locationModalVisible, setLocationModalVisible] = useState(false);

  const [weatherData, setWeatherData] = useState<any>(null);
  const [healthScore, setHealthScore] = useState<number>(98);
  const [todaySavings, setTodaySavings] = useState<number>(142);
  const [plantCapacity, setPlantCapacity] = useState<number>(15.0);

  const activeInstallationId = user?.primary_installation_id || 'INST_PUD_001';

  // 1. Detect location on mount
  useEffect(() => {
    async function initLocation() {
      setDetectingLoc(true);
      try {
        const detected = await detectDeviceLocation();
        setLocation(detected);
        fetchWeather(detected.latitude, detected.longitude);
      } catch (err) {
        console.warn('Initial location detection error:', err);
      } finally {
        setDetectingLoc(false);
      }
    }
    initLocation();
  }, []);

  // 2. Fetch live weather & solar irradiance for coordinates
  const fetchWeather = async (lat: number, lon: number) => {
    try {
      const data = await api.getWeatherByCoordinates(lat, lon);
      if (data && data.current) {
        setWeatherData(data.current);
      }
    } catch (e) {
      console.warn('Weather by coordinates fetch error:', e);
    }
  };

  // 3. Fetch plant health & financial telemetry
  useEffect(() => {
    async function loadPlantTelemetry() {
      try {
        const health = await api.getPlantHealth(activeInstallationId);
        if (health && health.health_score !== undefined) {
          setHealthScore(health.health_score);
        }

        const fin = await api.getFinancials(activeInstallationId);
        if (fin && fin.daily_savings !== undefined) {
          setTodaySavings(fin.daily_savings);
        }

        const inst = await api.getInstallation(activeInstallationId);
        if (inst && inst.capacity_kw) {
          setPlantCapacity(inst.capacity_kw);
        }
      } catch (e) {
        console.warn('Plant telemetry fetch error:', e);
      }
    }
    loadPlantTelemetry();
  }, [activeInstallationId]);

  const handleSelectLocation = (hub: LocationInfo) => {
    setLocation(hub);
    setLocationModalVisible(false);
    fetchWeather(hub.latitude, hub.longitude);
  };

  const handleRefreshGps = async () => {
    setDetectingLoc(true);
    try {
      const detected = await detectDeviceLocation();
      setLocation(detected);
      fetchWeather(detected.latitude, detected.longitude);
    } finally {
      setDetectingLoc(false);
    }
  };

  // Extract clean first name or fallback
  const displayName = user?.full_name ? user.full_name.trim().split(' ')[0] : 'Operator';

  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar style="dark" />

      {/* Top App Bar / Brand Header */}
      <View style={styles.header}>
        <View style={styles.headerRow}>
          <View>
            <Text style={styles.greetingText}>Welcome back,</Text>
            <Text style={styles.userNameText}>{displayName}</Text>
          </View>
          <View style={styles.headerActions}>
            <TouchableOpacity
              style={styles.headerIconButton}
              onPress={() => router.push('/alerts')}
              activeOpacity={0.7}>
              <MaterialIcons name="notifications" size={20} color={colors.onSurface} />
              <View style={styles.notificationDot} />
            </TouchableOpacity>
            <TouchableOpacity
              style={styles.avatarButton}
              onPress={() => router.push('/profile')}
              activeOpacity={0.7}>
              <MaterialIcons name="person" size={20} color={colors.primary} />
            </TouchableOpacity>
          </View>
        </View>

        {/* System Telemetry Status Strip with Live Location */}
        <View style={styles.telemetryStrip}>
          <TouchableOpacity
            style={styles.telemetryLeft}
            onPress={() => setLocationModalVisible(true)}
            activeOpacity={0.8}
          >
            <View style={styles.livePulseOuter}>
              <View style={styles.livePulseInner} />
            </View>
            <Text style={styles.telemetryText}>
              {location.cityName} {location.regionName ? `(${location.regionName})` : ''} • {plantCapacity} kW
            </Text>
            <MaterialIcons name="arrow-drop-down" size={16} color={colors.primary} />
          </TouchableOpacity>
          <View style={styles.liveBadgeRow}>
            {location.isGpsDetected && (
              <View style={styles.gpsPill}>
                <MaterialIcons name="gps-fixed" size={10} color="#006946" />
                <Text style={styles.gpsPillText}>GPS</Text>
              </View>
            )}
            <Text style={styles.liveBadgeText}>LIVE</Text>
          </View>
        </View>
      </View>

      <ScrollView
        style={styles.scrollArea}
        contentContainerStyle={styles.scrollContent}
        showsVerticalScrollIndicator={false}>

        {/* 1. Hero Card: Today's Solar Forecast */}
        <View style={styles.card}>
          <View style={styles.forecastHeader}>
            <View>
              <View style={styles.forecastLabelRow}>
                <View style={styles.greenDot} />
                <Text style={styles.forecastLabel}>Expected Generation</Text>
              </View>
              <View style={styles.metricRow}>
                <Text style={styles.metricBig}>24.6</Text>
                <Text style={styles.metricUnit}>kWh</Text>
              </View>
            </View>

            {/* Reliability Pill */}
            <View style={styles.reliabilityContainer}>
              <View style={styles.reliabilityPill}>
                <View style={styles.reliabilityDot} />
                <Text style={styles.reliabilityText}>Reliability: High (94%)</Text>
              </View>
              <Text style={styles.rangeText}>Range: 22.8 – 26.4 kWh</Text>
            </View>
          </View>

          {/* Daylight Curve Chart */}
          <View style={styles.chartSection}>
            <View style={styles.chartHeaderRow}>
              <Text style={styles.chartTitle}>Today's Generation Profile</Text>
              <View style={styles.nowPill}>
                <Text style={styles.nowPillText}>11:30 AM Now</Text>
              </View>
            </View>

            {/* SVG Curve */}
            <View style={styles.svgWrapper}>
              <Svg width="100%" height={120} viewBox="0 0 320 120">
                <Defs>
                  <LinearGradient id="solarFill" x1="0" y1="0" x2="0" y2="1">
                    <Stop offset="0" stopColor={colors.primaryContainer} stopOpacity="0.25" />
                    <Stop offset="1" stopColor={colors.primaryContainer} stopOpacity="0" />
                  </LinearGradient>
                </Defs>
                <Line x1="0" y1="20" x2="320" y2="20" stroke="#F0F4F2" strokeWidth="1" />
                <Line x1="0" y1="60" x2="320" y2="60" stroke="#F0F4F2" strokeWidth="1" />
                <Line x1="0" y1="100" x2="320" y2="100" stroke={colors.border} strokeWidth="1" />

                {/* Predicted curve (dashed) */}
                <Path
                  d="M 20 100 Q 80 95, 120 40 T 170 18 T 220 45 Q 265 92, 300 100"
                  fill="none"
                  stroke={colors.primaryContainer}
                  strokeWidth="2"
                  strokeDasharray="4 4"
                />

                {/* Actual Area up to 11:30 AM */}
                <Path
                  d="M 20 100 Q 80 95, 120 40 T 152 24 L 152 100 Z"
                  fill="url(#solarFill)"
                />

                {/* Actual Line */}
                <Path
                  d="M 20 100 Q 80 95, 120 40 T 152 24"
                  fill="none"
                  stroke={colors.primary}
                  strokeWidth="2.5"
                />

                {/* Vertical Reticle line at 11:30 AM */}
                <Line
                  x1="152"
                  y1="10"
                  x2="152"
                  y2="100"
                  stroke={colors.outlineVariant}
                  strokeWidth="1"
                  strokeDasharray="2 2"
                />

                {/* Current Marker Point */}
                <Circle cx="152" cy="24" r="5" fill="#FFFFFF" stroke={colors.primary} strokeWidth="2.5" />
                <Circle cx="152" cy="24" r="2" fill={colors.primary} />

                {/* Peak Label */}
                <SvgText x="170" y="14" fill={colors.onSurfaceVariant} fontSize="9" fontWeight="600">
                  Peak 3.8 kW
                </SvgText>
              </Svg>

              <View style={styles.chartTimeLabels}>
                <Text style={styles.timeLabel}>6 AM</Text>
                <Text style={styles.timeLabel}>9 AM</Text>
                <Text style={[styles.timeLabel, styles.timeLabelActive]}>12 PM</Text>
                <Text style={styles.timeLabel}>3 PM</Text>
                <Text style={styles.timeLabel}>6 PM</Text>
              </View>
            </View>

            {/* Chart Legend */}
            <View style={styles.legendRow}>
              <View style={styles.legendItem}>
                <View style={styles.legendDash} />
                <Text style={styles.legendText}>Predicted Forecast</Text>
              </View>
              <View style={styles.legendItem}>
                <View style={styles.legendDot} />
                <Text style={styles.legendTextBold}>Actual: 11.8 kWh</Text>
              </View>
            </View>
          </View>
        </View>

        {/* Phase 2: Solar Intelligence Suite Launcher Grid */}
        <View style={styles.card}>
          <View style={styles.suiteHeader}>
            <Text style={styles.suiteTitle}>Solar Intelligence Suite</Text>
            <View style={styles.suiteBadge}>
              <Text style={styles.suiteBadgeText}>PHASE 2</Text>
            </View>
          </View>
          <View style={styles.suiteGrid}>
            <TouchableOpacity
              style={styles.suiteItem}
              onPress={() => router.push('/copilot')}
              activeOpacity={0.7}
            >
              <View style={[styles.suiteIconWrap, { backgroundColor: '#E8F5E9' }]}>
                <MaterialIcons name="auto-awesome" size={20} color="#006946" />
              </View>
              <Text style={styles.suiteItemTitle}>AI Copilot</Text>
              <Text style={styles.suiteItemSub}>Chat & Advice</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.suiteItem}
              onPress={() => router.push('/digital-twin')}
              activeOpacity={0.7}
            >
              <View style={[styles.suiteIconWrap, { backgroundColor: '#E0F2FE' }]}>
                <MaterialIcons name="science" size={20} color="#0284C7" />
              </View>
              <Text style={styles.suiteItemTitle}>Digital Twin</Text>
              <Text style={styles.suiteItemSub}>Simulations</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.suiteItem}
              onPress={() => router.push('/financial')}
              activeOpacity={0.7}
            >
              <View style={[styles.suiteIconWrap, { backgroundColor: '#FEF3C7' }]}>
                <MaterialIcons name="account-balance-wallet" size={20} color="#D97706" />
              </View>
              <Text style={styles.suiteItemTitle}>Financials</Text>
              <Text style={styles.suiteItemSub}>Tariff & ROI</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.suiteItem}
              onPress={() => router.push('/battery')}
              activeOpacity={0.7}
            >
              <View style={[styles.suiteIconWrap, { backgroundColor: '#EDE9FE' }]}>
                <MaterialIcons name="battery-charging-full" size={20} color="#7C3AED" />
              </View>
              <Text style={styles.suiteItemTitle}>Battery Opt</Text>
              <Text style={styles.suiteItemSub}>Peak Shaving</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.suiteItem}
              onPress={() => router.push('/map')}
              activeOpacity={0.7}
            >
              <View style={[styles.suiteIconWrap, { backgroundColor: '#FCE7F3' }]}>
                <MaterialIcons name="map" size={20} color="#DB2777" />
              </View>
              <Text style={styles.suiteItemTitle}>Fleet Map</Text>
              <Text style={styles.suiteItemSub}>Multi-Site GPS</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.suiteItem}
              onPress={() => router.push('/risk')}
              activeOpacity={0.7}
            >
              <View style={[styles.suiteIconWrap, { backgroundColor: '#DCFCE7' }]}>
                <MaterialIcons name="shield" size={20} color="#16A34A" />
              </View>
              <Text style={styles.suiteItemTitle}>Forecast Risk</Text>
              <Text style={styles.suiteItemSub}>Conformal P90</Text>
            </TouchableOpacity>
          </View>
        </View>

        {/* 2. Early Warning Alert Card */}
        <TouchableOpacity
          style={styles.warningCard}
          onPress={() => router.push('/alerts')}
          activeOpacity={0.85}>
          <View style={styles.warningRow}>
            <View style={styles.warningIconBox}>
              <MaterialIcons name="cloud-sync" size={18} color={colors.warning} />
            </View>
            <View style={styles.warningTextCol}>
              <View style={styles.warningBadge}>
                <Text style={styles.warningBadgeText}>WEATHER IMPACT</Text>
              </View>
              <Text style={styles.warningTitle}>Possible Generation Drop: 2:00 PM – 3:30 PM</Text>
            </View>
          </View>
          <Text style={styles.warningDescription}>
            Dense overcast cloud front arriving from South-West. Expected generation reduction of ~35%. Grid draw may momentarily compensate.
          </Text>
        </TouchableOpacity>

        {/* 3. Weather & Environmental Telemetry */}
        <View style={styles.card}>
          <View style={styles.telemetryHeader}>
            <Text style={styles.cardHeaderTitle}>Environmental Telemetry</Text>
            <TouchableOpacity
              style={styles.locationTag}
              onPress={() => setLocationModalVisible(true)}
              activeOpacity={0.7}
            >
              <MaterialIcons name="my-location" size={13} color={colors.primary} />
              <Text style={styles.locationText}>{location.cityName}</Text>
            </TouchableOpacity>
          </View>

          <View style={styles.weatherGrid}>
            <View style={styles.weatherCol}>
              <View style={styles.weatherIconBg}>
                <MaterialIcons name="wb-sunny" size={18} color={colors.warning} />
              </View>
              <Text style={styles.weatherStatVal}>
                {weatherData ? `${weatherData.temperature_c}°C` : '29°C'}
              </Text>
              <Text style={styles.weatherStatSub}>
                {weatherData?.condition_text || 'Partly Sunny'}
              </Text>
            </View>

            <View style={[styles.weatherCol, styles.weatherColBorder]}>
              <View style={styles.weatherIconBg}>
                <MaterialIcons name="filter-drama" size={18} color={colors.outline} />
              </View>
              <Text style={styles.weatherStatVal}>
                {weatherData ? `${Math.round(weatherData.cloud_cover_pct)}%` : '32%'}
              </Text>
              <Text style={styles.weatherStatSub}>Cloud Cover</Text>
            </View>

            <View style={styles.weatherCol}>
              <View style={styles.weatherIconBg}>
                <MaterialIcons name="solar-power" size={18} color={colors.primary} />
              </View>
              <Text style={styles.weatherStatVal}>
                {weatherData ? `${Math.round(weatherData.shortwave_irradiance_w_m2)}` : '840'}
              </Text>
              <Text style={styles.weatherStatSub}>W/m² Irradiance</Text>
            </View>
          </View>
        </View>

        {/* 4. Energy & Savings Summary Grid */}
        <View style={styles.summaryGrid}>
          <View style={styles.summaryBox}>
            <View style={styles.summaryBoxTop}>
              <Text style={styles.summaryBoxLabel}>Plant Rating</Text>
              <MaterialIcons name="bolt" size={16} color={colors.primary} />
            </View>
            <Text style={styles.summaryBoxVal}>{plantCapacity}</Text>
            <Text style={styles.summaryBoxUnit}>kW Nameplate</Text>
          </View>

          <View style={styles.summaryBox}>
            <View style={styles.summaryBoxTop}>
              <Text style={styles.summaryBoxLabel}>Daily Value</Text>
              <MaterialIcons name="currency-rupee" size={16} color={colors.primary} />
            </View>
            <Text style={[styles.summaryBoxVal, { color: colors.primary }]}>₹{todaySavings}</Text>
            <Text style={[styles.summaryBoxUnit, { color: colors.primary, fontWeight: '600' }]}>
              Estimated Savings
            </Text>
          </View>

          <View style={styles.summaryBox}>
            <View style={styles.summaryBoxTop}>
              <Text style={styles.summaryBoxLabel}>Plant Health</Text>
              <MaterialIcons name="verified" size={16} color={colors.primaryContainer} />
            </View>
            <Text style={styles.summaryBoxVal}>{healthScore}%</Text>
            <Text style={[styles.summaryBoxUnit, { color: colors.primaryContainer, fontWeight: '600' }]}>
              {healthScore >= 90 ? 'Optimal' : 'Needs Check'}
            </Text>
          </View>
        </View>

        {/* Plant Health & Optimization Callout */}
        <View style={styles.healthCallout}>
          <View style={styles.healthLeft}>
            <MaterialIcons
              name={healthScore >= 90 ? 'check-circle' : 'warning-amber'}
              size={20}
              color={healthScore >= 90 ? colors.primary : '#D97706'}
            />
            <Text style={styles.healthText}>
              {healthScore >= 90
                ? 'Rooftop inverters synchronised & healthy'
                : 'Variance flagged in recent telemetry cycles'}
            </Text>
          </View>
          <TouchableOpacity onPress={() => router.push('/risk')}>
            <Text style={styles.diagnosticsBtn}>Risk Analysis</Text>
          </TouchableOpacity>
        </View>
      </ScrollView>

      {/* Location Selector Modal */}
      <Modal
        visible={locationModalVisible}
        transparent
        animationType="slide"
        onRequestClose={() => setLocationModalVisible(false)}
      >
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Select Solar Region</Text>
              <TouchableOpacity onPress={() => setLocationModalVisible(false)}>
                <MaterialIcons name="close" size={24} color="#64748B" />
              </TouchableOpacity>
            </View>

            <TouchableOpacity
              style={styles.gpsDetectBtn}
              onPress={handleRefreshGps}
              disabled={detectingLoc}
            >
              {detectingLoc ? (
                <ActivityIndicator color="#006946" />
              ) : (
                <>
                  <MaterialIcons name="my-location" size={20} color="#006946" />
                  <Text style={styles.gpsDetectText}>Auto-Detect Device Location via GPS</Text>
                </>
              )}
            </TouchableOpacity>

            <Text style={styles.modalSectionTitle}>Verified Pilot Solar Hubs</Text>
            {PRESET_SOLAR_HUBS.map((hub, i) => (
              <TouchableOpacity
                key={i}
                style={[
                  styles.hubItem,
                  location.cityName === hub.cityName && styles.hubItemActive,
                ]}
                onPress={() => handleSelectLocation(hub)}
              >
                <View>
                  <Text style={styles.hubCity}>{hub.cityName}</Text>
                  <Text style={styles.hubCoords}>
                    {hub.regionName} • {hub.latitude}°N, {hub.longitude}°E
                  </Text>
                </View>
                {location.cityName === hub.cityName && (
                  <MaterialIcons name="check" size={20} color="#006946" />
                )}
              </TouchableOpacity>
            ))}
          </View>
        </View>
      </Modal>

      {/* Persistent 5-Tab Navigation Bar */}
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
  },
  headerRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  greetingText: {
    fontSize: typography.bodySM.fontSize,
    color: colors.onSurfaceVariant,
  },
  userNameText: {
    fontSize: typography.headlineMD.fontSize,
    fontWeight: '700',
    color: colors.onSurface,
  },
  headerActions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  headerIconButton: {
    width: 38,
    height: 38,
    borderRadius: radii.md,
    backgroundColor: colors.background,
    borderWidth: 1,
    borderColor: colors.border,
    alignItems: 'center',
    justifyContent: 'center',
    position: 'relative',
  },
  notificationDot: {
    position: 'absolute',
    top: 6,
    right: 6,
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: colors.warning,
    borderWidth: 1.5,
    borderColor: colors.surfaceContainerLowest,
  },
  avatarButton: {
    width: 38,
    height: 38,
    borderRadius: radii.md,
    backgroundColor: colors.surfaceContainerLow,
    borderWidth: 1,
    borderColor: colors.border,
    alignItems: 'center',
    justifyContent: 'center',
  },
  telemetryStrip: {
    marginTop: spacing.sm,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: colors.surfaceContainerLow,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radii.md,
    paddingVertical: 6,
    paddingHorizontal: spacing.sm,
  },
  telemetryLeft: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  livePulseOuter: {
    width: 10,
    height: 10,
    borderRadius: 5,
    backgroundColor: colors.secondaryContainer,
    alignItems: 'center',
    justifyContent: 'center',
  },
  livePulseInner: {
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: colors.primary,
  },
  telemetryText: {
    fontSize: typography.labelSM.fontSize,
    fontWeight: '600',
    color: colors.onSurface,
  },
  liveBadgeText: {
    fontSize: 10,
    fontWeight: '800',
    color: colors.primary,
    letterSpacing: 0.5,
  },
  scrollArea: {
    flex: 1,
  },
  scrollContent: {
    padding: spacing.md,
    paddingBottom: 85,
    gap: spacing.md,
  },
  card: {
    backgroundColor: colors.surfaceContainerLowest,
    borderRadius: radii.xl,
    padding: spacing.md,
    borderWidth: 1,
    borderColor: colors.border,
  },
  forecastHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
  },
  forecastLabelRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    marginBottom: 4,
  },
  greenDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: colors.primary,
  },
  forecastLabel: {
    fontSize: typography.bodySM.fontSize,
    color: colors.onSurfaceVariant,
    fontWeight: '500',
  },
  metricRow: {
    flexDirection: 'row',
    alignItems: 'baseline',
    gap: 4,
  },
  metricBig: {
    fontSize: typography.metricDisplay.fontSize,
    fontWeight: '800',
    color: colors.onSurface,
  },
  metricUnit: {
    fontSize: typography.headlineMD.fontSize,
    fontWeight: '600',
    color: colors.onSurfaceVariant,
  },
  reliabilityContainer: {
    alignItems: 'flex-end',
    gap: 4,
  },
  reliabilityPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: colors.secondaryAccent,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: radii.full,
  },
  reliabilityDot: {
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: colors.primaryContainer,
  },
  reliabilityText: {
    fontSize: typography.labelSM.fontSize,
    fontWeight: '700',
    color: colors.primaryContainer,
  },
  rangeText: {
    fontSize: 11,
    color: colors.onSurfaceVariant,
  },
  chartSection: {
    marginTop: spacing.md,
    paddingTop: spacing.sm,
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
  chartHeaderRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: spacing.xs,
  },
  chartTitle: {
    fontSize: typography.labelSM.fontSize,
    fontWeight: '600',
    color: colors.onSurfaceVariant,
  },
  nowPill: {
    backgroundColor: colors.secondaryAccent,
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: radii.sm,
  },
  nowPillText: {
    fontSize: typography.labelSM.fontSize,
    fontWeight: '700',
    color: colors.primary,
  },
  svgWrapper: {
    width: '100%',
    height: 120,
    marginVertical: spacing.xs,
  },
  chartTimeLabels: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingHorizontal: 4,
    marginTop: 2,
  },
  timeLabel: {
    fontSize: 10,
    color: colors.outline,
  },
  timeLabelActive: {
    fontWeight: '700',
    color: colors.primary,
  },
  legendRow: {
    marginTop: spacing.sm,
    paddingTop: spacing.xs,
    borderTopWidth: 1,
    borderTopColor: colors.border,
    flexDirection: 'row',
    justifyContent: 'space-between',
  },
  legendItem: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  legendDash: {
    width: 14,
    height: 2,
    borderTopWidth: 2,
    borderStyle: 'dashed',
    borderColor: colors.primaryContainer,
  },
  legendDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: colors.primary,
  },
  legendText: {
    fontSize: 11,
    color: colors.onSurfaceVariant,
  },
  legendTextBold: {
    fontSize: 11,
    fontWeight: '600',
    color: colors.onSurface,
  },
  warningCard: {
    backgroundColor: colors.surfaceContainerLowest,
    borderRadius: radii.xl,
    padding: spacing.md,
    borderWidth: 1,
    borderColor: colors.border,
    borderLeftWidth: 4,
    borderLeftColor: colors.warning,
  },
  warningRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: spacing.sm,
  },
  warningIconBox: {
    width: 32,
    height: 32,
    borderRadius: radii.md,
    backgroundColor: colors.warningBg,
    alignItems: 'center',
    justifyContent: 'center',
  },
  warningTextCol: {
    flex: 1,
  },
  warningBadge: {
    backgroundColor: colors.warningBg,
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: radii.sm,
    alignSelf: 'flex-start',
    marginBottom: 4,
  },
  warningBadgeText: {
    fontSize: 10,
    fontWeight: '700',
    color: colors.warning,
  },
  warningTitle: {
    fontSize: typography.bodyMD.fontSize,
    fontWeight: '700',
    color: colors.onSurface,
  },
  warningDescription: {
    fontSize: typography.bodySM.fontSize,
    color: colors.onSurfaceVariant,
    marginTop: spacing.xs,
    paddingLeft: 40,
    lineHeight: 18,
  },
  telemetryHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: spacing.sm,
  },
  cardHeaderTitle: {
    fontSize: typography.labelMD.fontSize,
    fontWeight: '700',
    color: colors.onSurface,
  },
  locationTag: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 3,
  },
  locationText: {
    fontSize: typography.labelSM.fontSize,
    fontWeight: '600',
    color: colors.primary,
  },
  weatherGrid: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-around',
  },
  weatherCol: {
    flex: 1,
    alignItems: 'center',
  },
  weatherColBorder: {
    borderLeftWidth: 1,
    borderRightWidth: 1,
    borderColor: colors.border,
  },
  weatherIconBg: {
    width: 34,
    height: 34,
    borderRadius: radii.md,
    backgroundColor: colors.surfaceContainerLow,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 4,
  },
  weatherStatVal: {
    fontSize: typography.headlineMD.fontSize,
    fontWeight: '700',
    color: colors.onSurface,
  },
  weatherStatSub: {
    fontSize: typography.labelSM.fontSize,
    color: colors.onSurfaceVariant,
    marginTop: 2,
  },
  summaryGrid: {
    flexDirection: 'row',
    gap: spacing.sm,
  },
  summaryBox: {
    flex: 1,
    backgroundColor: colors.surfaceContainerLowest,
    borderRadius: radii.lg,
    padding: spacing.sm,
    borderWidth: 1,
    borderColor: colors.border,
    justifyContent: 'space-between',
  },
  summaryBoxTop: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 4,
  },
  summaryBoxLabel: {
    fontSize: 11,
    color: colors.onSurfaceVariant,
    fontWeight: '500',
  },
  summaryBoxVal: {
    fontSize: typography.headlineMD.fontSize,
    fontWeight: '700',
    color: colors.onSurface,
  },
  summaryBoxUnit: {
    fontSize: 10,
    color: colors.onSurfaceVariant,
    marginTop: 2,
  },
  healthCallout: {
    backgroundColor: colors.surfaceContainerLow,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radii.lg,
    padding: spacing.sm,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  healthLeft: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    flex: 1,
  },
  healthText: {
    fontSize: typography.bodySM.fontSize,
    color: colors.onSurface,
    fontWeight: '500',
  },
  diagnosticsBtn: {
    fontSize: typography.labelSM.fontSize,
    color: colors.primary,
    fontWeight: '700',
  },
  suiteHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 14,
  },
  suiteTitle: {
    fontSize: typography.labelMD.fontSize,
    fontWeight: '700',
    color: colors.onSurface,
  },
  suiteBadge: {
    backgroundColor: '#E8F5E9',
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 8,
  },
  suiteBadgeText: {
    fontSize: 10,
    fontWeight: '800',
    color: '#006946',
  },
  suiteGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 10,
    justifyContent: 'space-between',
  },
  suiteItem: {
    width: '31%',
    backgroundColor: '#F8FAFC',
    borderRadius: 12,
    padding: 10,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: '#E2E8F0',
  },
  suiteIconWrap: {
    width: 36,
    height: 36,
    borderRadius: 18,
    justifyContent: 'center',
    alignItems: 'center',
    marginBottom: 6,
  },
  suiteItemTitle: {
    fontSize: 11,
    fontWeight: '700',
    color: '#0F172A',
    textAlign: 'center',
  },
  suiteItemSub: {
    fontSize: 9,
    color: '#64748B',
    textAlign: 'center',
    marginTop: 2,
  },
  liveBadgeRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  gpsPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 3,
    backgroundColor: '#E8F5E9',
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 8,
  },
  gpsPillText: {
    fontSize: 9,
    fontWeight: '800',
    color: '#006946',
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0, 0, 0, 0.45)',
    justifyContent: 'flex-end',
  },
  modalContent: {
    backgroundColor: '#FFFFFF',
    borderTopLeftRadius: 24,
    borderTopRightRadius: 24,
    padding: 20,
    paddingBottom: 40,
  },
  modalHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 16,
  },
  modalTitle: {
    fontSize: 17,
    fontWeight: '700',
    color: '#0F172A',
  },
  gpsDetectBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    backgroundColor: '#E8F5E9',
    paddingVertical: 14,
    borderRadius: 12,
    marginBottom: 16,
  },
  gpsDetectText: {
    fontSize: 13,
    fontWeight: '700',
    color: '#006946',
  },
  modalSectionTitle: {
    fontSize: 12,
    fontWeight: '700',
    color: '#64748B',
    marginBottom: 10,
    textTransform: 'uppercase',
  },
  hubItem: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 12,
    paddingHorizontal: 12,
    borderRadius: 10,
    marginBottom: 6,
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: '#E2E8F0',
  },
  hubItemActive: {
    borderColor: '#006946',
    backgroundColor: '#F0FDF4',
  },
  hubCity: {
    fontSize: 14,
    fontWeight: '700',
    color: '#0F172A',
  },
  hubCoords: {
    fontSize: 11,
    color: '#64748B',
    marginTop: 2,
  },
});

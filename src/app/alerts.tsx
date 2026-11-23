import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  ScrollView,
  TouchableOpacity,
  StyleSheet,
  SafeAreaView,
  ActivityIndicator,
} from 'react-native';
import { StatusBar } from 'expo-status-bar';
import { MaterialIcons } from '@expo/vector-icons';
import { colors, radii, spacing, typography } from '@/theme';
import { BottomNav } from '@/components/bottom-nav';
import { api } from '@/services/api';

export default function AlertsScreen() {
  const [activeFilter, setActiveFilter] = useState<'all' | 'weather' | 'performance' | 'forecast'>('all');
  const [healthInfo, setHealthInfo] = useState<any>({ health_score: 98, status: 'Optimal' });
  const [backendAlerts, setBackendAlerts] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    async function loadAlertsData() {
      setLoading(true);
      try {
        const health = await api.getPlantHealth('INST_PUD_001');
        if (health) setHealthInfo(health);

        const list = await api.getAnomalies('INST_PUD_001');
        if (list) setBackendAlerts(list);
      } catch (err) {
        console.warn('Alerts fetch error:', err);
      } finally {
        setLoading(false);
      }
    }
    loadAlertsData();
  }, []);

  const filterChips = [
    { id: 'all', label: 'All', count: backendAlerts.length > 0 ? backendAlerts.length : 3 },
    { id: 'weather', label: 'Weather', count: 1, icon: 'cloud' as const },
    { id: 'performance', label: 'Performance', count: 1, icon: 'speed' as const },
    { id: 'forecast', label: 'Forecast', count: 1, icon: 'query-stats' as const },
  ];

  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar style="dark" />

      {/* Top App Bar Header */}
      <View style={styles.header}>
        <View style={styles.headerLeft}>
          <View style={styles.headerIconBox}>
            <MaterialIcons name="solar-power" size={20} color={colors.primary} />
          </View>
          <Text style={styles.headerTitle}>Alerts & Insights</Text>
        </View>

        <View style={styles.headerActions}>
          <TouchableOpacity style={styles.markReadBtn} activeOpacity={0.7}>
            <MaterialIcons name="done-all" size={18} color={colors.primary} />
            <Text style={styles.markReadText}>Read all</Text>
          </TouchableOpacity>
          <TouchableOpacity style={styles.filterBtn} activeOpacity={0.7}>
            <MaterialIcons name="tune" size={18} color={colors.onSurfaceVariant} />
          </TouchableOpacity>
        </View>
      </View>

      <ScrollView
        style={styles.scrollArea}
        contentContainerStyle={styles.scrollContent}
        showsVerticalScrollIndicator={false}>

        {/* 3. Status Strip: Nominal System Health */}
        <View style={styles.healthStrip}>
          <View style={styles.healthCheckCircle}>
            <MaterialIcons
              name={healthInfo.health_score >= 90 ? 'check' : 'warning'}
              size={15}
              color="#FFFFFF"
            />
          </View>
          <View style={styles.healthTextCol}>
            <Text style={styles.healthTitle}>
              Live System Health: {healthInfo.health_score}/100 ({healthInfo.status})
            </Text>
            <Text style={styles.healthSub}>
              {healthInfo.health_score >= 90
                ? 'No critical equipment faults detected • Inverters synchronized'
                : 'Operational variance detected • Review diagnosed root causes'}
            </Text>
          </View>
          <View style={styles.onlineBadge}>
            <Text style={styles.onlineBadgeText}>ONLINE</Text>
          </View>
        </View>

        {/* 4. Interactive Filter Chips Bar */}
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={styles.filterBar}>
          {filterChips.map((chip) => {
            const isSelected = activeFilter === chip.id;
            return (
              <TouchableOpacity
                key={chip.id}
                onPress={() => setActiveFilter(chip.id as any)}
                activeOpacity={0.7}
                style={[
                  styles.chipBtn,
                  isSelected && styles.chipBtnSelected,
                ]}>
                {chip.icon && (
                  <MaterialIcons
                    name={chip.icon}
                    size={15}
                    color={isSelected ? colors.primaryContainer : colors.outline}
                  />
                )}
                <Text
                  style={[
                    styles.chipLabel,
                    isSelected && styles.chipLabelSelected,
                  ]}>
                  {chip.label}
                </Text>
                <View
                  style={[
                    styles.chipCountPill,
                    isSelected && styles.chipCountPillSelected,
                  ]}>
                  <Text
                    style={[
                      styles.chipCountText,
                      isSelected && styles.chipCountTextSelected,
                    ]}>
                    {chip.count}
                  </Text>
                </View>
              </TouchableOpacity>
            );
          })}
        </ScrollView>

        {/* CARD 1: Soft Amber / Weather Impact - Active */}
        <View style={[styles.alertCard, styles.amberAccentCard]}>
          <View style={styles.accentBarAmber} />
          <View style={styles.alertCardTop}>
            <View style={styles.badgeRow}>
              <View style={[styles.alertIconSquare, { backgroundColor: colors.warningBg }]}>
                <MaterialIcons name="thunderstorm" size={18} color={colors.warning} />
              </View>
              <View style={[styles.categoryBadge, { backgroundColor: colors.warningBg }]}>
                <View style={[styles.pulseDot, { backgroundColor: colors.warning }]} />
                <Text style={[styles.categoryBadgeText, { color: colors.warning }]}>
                  Weather Impact • Active
                </Text>
              </View>
            </View>
            <Text style={styles.timeAgoText}>Now</Text>
          </View>

          <Text style={styles.alertTitle}>Possible Solar Generation Drop</Text>

          <View style={styles.metaRow}>
            <MaterialIcons name="schedule" size={14} color={colors.outline} />
            <Text style={styles.metaTime}>Today, 2:00 PM – 3:30 PM</Text>
            <Text style={styles.metaSeverity}>(Severity: Moderate)</Text>
          </View>

          <Text style={styles.alertExplanation}>
            Localized convective cloud cover detected moving east over Indiranagar rooftop cluster. Generation may drop 30–40% below clear-sky baseline.
          </Text>

          <View style={styles.recommendationBox}>
            <MaterialIcons name="tips-and-updates" size={18} color={colors.primary} />
            <View style={styles.recTextCol}>
              <Text style={styles.recLabel}>RECOMMENDED ACTION</Text>
              <Text style={styles.recContent}>
                Consider shifting high-load appliances (washing machine, EV charging) to morning hours before 1:30 PM.
              </Text>
            </View>
          </View>
        </View>

        {/* CARD 2: Informational / Weather Insight */}
        <View style={styles.alertCard}>
          <View style={styles.alertCardTop}>
            <View style={styles.badgeRow}>
              <View style={styles.alertIconSquare}>
                <MaterialIcons name="satellite-alt" size={18} color={colors.primary} />
              </View>
              <View style={styles.categoryBadge}>
                <View style={styles.pulseDot} />
                <Text style={styles.categoryBadgeText}>Weather Insight</Text>
              </View>
            </View>
            <Text style={styles.timeAgoText}>45m ago</Text>
          </View>

          <Text style={styles.alertTitle}>Cloud Cover Increasing Ahead of Schedule</Text>

          <View style={styles.metaRow}>
            <MaterialIcons name="schedule" size={14} color={colors.outline} />
            <Text style={styles.metaTime}>Today, 11:15 AM</Text>
            <Text style={styles.metaSeverity}>(Severity: Advisory)</Text>
          </View>

          <Text style={styles.alertExplanation}>
            Satellite imagery shows thin cirrus clouds developing 45 mins earlier than initial 06:00 forecast model.
          </Text>

          <View style={styles.recommendationBox}>
            <MaterialIcons name="auto-mode" size={18} color={colors.tertiary} />
            <View style={styles.recTextCol}>
              <Text style={[styles.recLabel, { color: colors.tertiary }]}>
                AUTONOMOUS TELEMETRY ACTION
              </Text>
              <Text style={styles.recContent}>
                Telemetry model automatically recalibrated. Afternoon forecast adjusted by{' '}
                <Text style={{ fontWeight: '700', color: colors.primary }}>-1.2 kWh</Text>.
              </Text>
            </View>
          </View>
        </View>

        {/* CARD 3: Warning / Performance Diagnostic */}
        <View style={styles.alertCard}>
          <View style={styles.alertCardTop}>
            <View style={styles.badgeRow}>
              <View style={[styles.alertIconSquare, { backgroundColor: colors.surfaceContainer }]}>
                <MaterialIcons name="schedule" size={18} color={colors.onSurfaceVariant} />
              </View>
              <View style={[styles.categoryBadge, { backgroundColor: colors.surfaceContainer }]}>
                <View style={[styles.pulseDot, { backgroundColor: colors.outline }]} />
                <Text style={[styles.categoryBadgeText, { color: colors.onSurfaceVariant }]}>
                  Performance Diagnostic
                </Text>
              </View>
            </View>
            <Text style={styles.timeAgoText}>Yesterday</Text>
          </View>

          <Text style={styles.alertTitle}>Lower-than-expected Generation Recorded</Text>

          <View style={styles.metaRow}>
            <MaterialIcons name="schedule" size={14} color={colors.outline} />
            <Text style={styles.metaTime}>Yesterday, 3:00 PM – 4:30 PM</Text>
            <Text style={styles.metaSeverity}>(Severity: Low)</Text>
          </View>

          <Text style={styles.alertExplanation}>
            Panels produced 18% less than theoretical irradiance calculation. Not an inverter fault; likely temporary shading or localized dust/soiling.
          </Text>

          <View style={styles.recommendationBox}>
            <MaterialIcons name="cleaning-services" size={18} color={colors.onSurfaceVariant} />
            <View style={styles.recTextCol}>
              <Text style={[styles.recLabel, { color: colors.onSurfaceVariant }]}>
                DIAGNOSTIC RECOMMENDATION
              </Text>
              <Text style={styles.recContent}>
                Inspect panel surface if discrepancy persists across 3 consecutive sunny days.
              </Text>
            </View>
          </View>
        </View>

        {/* CARD 4: Neutral / Model Confidence */}
        <View style={styles.alertCard}>
          <View style={styles.alertCardTop}>
            <View style={styles.badgeRow}>
              <View style={[styles.alertIconSquare, { backgroundColor: colors.surfaceContainer }]}>
                <MaterialIcons name="analytics" size={18} color={colors.tertiary} />
              </View>
              <View style={[styles.categoryBadge, { backgroundColor: colors.surfaceContainer }]}>
                <View style={[styles.pulseDot, { backgroundColor: colors.tertiary }]} />
                <Text style={[styles.categoryBadgeText, { color: colors.tertiary }]}>
                  Model Confidence
                </Text>
              </View>
            </View>
            <Text style={styles.timeAgoText}>Sat Forecast</Text>
          </View>

          <Text style={styles.alertTitle}>Forecast Reliability is Low for Saturday</Text>

          <View style={styles.metaRow}>
            <MaterialIcons name="event" size={14} color={colors.outline} />
            <Text style={styles.metaTime}>2 days ahead</Text>
            <Text style={styles.metaSeverity}>(Severity: Informational)</Text>
          </View>

          <Text style={styles.alertExplanation}>
            Conflicting weather radar models for upcoming cyclonic depression. Confidence interval widened to ±25%.
          </Text>

          <View style={styles.recommendationBox}>
            <MaterialIcons name="update" size={18} color={colors.tertiary} />
            <View style={styles.recTextCol}>
              <Text style={[styles.recLabel, { color: colors.tertiary }]}>
                FOLLOW-UP WINDOW
              </Text>
              <Text style={styles.recContent}>
                Check updated forecast tomorrow at 07:00 AM for higher certainty.
              </Text>
            </View>
          </View>
        </View>

        {/* 6. Precision Early Warning Guarantee Notice */}
        <View style={styles.guaranteeBox}>
          <View style={styles.guaranteeIconCircle}>
            <MaterialIcons name="verified-user" size={18} color={colors.primary} />
          </View>
          <View style={styles.guaranteeTextCol}>
            <Text style={styles.guaranteeTitle}>Precision Early Warning Guarantee</Text>
            <Text style={styles.guaranteeDesc}>
              Critical hardware alarms (inverter grid disconnect, ground fault) will notify immediately via SMS/push.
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
    paddingVertical: spacing.sm,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  headerLeft: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  headerIconBox: {
    width: 34,
    height: 34,
    borderRadius: radii.md,
    backgroundColor: colors.surfaceContainerLow,
    alignItems: 'center',
    justifyContent: 'center',
  },
  headerTitle: {
    fontSize: typography.headlineMD.fontSize,
    fontWeight: '700',
    color: colors.onSurface,
  },
  headerActions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
  },
  markReadBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    paddingHorizontal: 8,
    paddingVertical: 5,
    borderRadius: radii.md,
  },
  markReadText: {
    fontSize: typography.labelMD.fontSize,
    fontWeight: '600',
    color: colors.primary,
  },
  filterBtn: {
    width: 34,
    height: 34,
    borderRadius: radii.md,
    alignItems: 'center',
    justifyContent: 'center',
  },
  scrollArea: {
    flex: 1,
  },
  scrollContent: {
    padding: spacing.md,
    paddingBottom: 85,
    gap: spacing.md,
  },
  healthStrip: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.secondaryAccent,
    borderWidth: 1,
    borderColor: 'rgba(22, 132, 91, 0.25)',
    borderRadius: radii.xl,
    paddingHorizontal: 14,
    paddingVertical: 10,
    gap: spacing.sm,
  },
  healthCheckCircle: {
    width: 24,
    height: 24,
    borderRadius: 12,
    backgroundColor: colors.primaryContainer,
    alignItems: 'center',
    justifyContent: 'center',
  },
  healthTextCol: {
    flex: 1,
  },
  healthTitle: {
    fontSize: typography.labelMD.fontSize,
    fontWeight: '700',
    color: colors.primaryContainer,
  },
  healthSub: {
    fontSize: typography.bodySM.fontSize,
    color: colors.onSurfaceVariant,
    marginTop: 1,
  },
  onlineBadge: {
    backgroundColor: 'rgba(22, 132, 91, 0.15)',
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: radii.full,
  },
  onlineBadgeText: {
    fontSize: 10,
    fontWeight: '800',
    color: colors.primaryContainer,
    letterSpacing: 0.5,
  },
  filterBar: {
    flexDirection: 'row',
    gap: spacing.sm,
    paddingVertical: 2,
  },
  chipBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: 14,
    paddingVertical: 6,
    borderRadius: radii.full,
    backgroundColor: colors.surfaceContainerLowest,
    borderWidth: 1,
    borderColor: colors.border,
  },
  chipBtnSelected: {
    backgroundColor: colors.secondaryAccent,
    borderColor: colors.primaryContainer,
  },
  chipLabel: {
    fontSize: typography.labelMD.fontSize,
    color: colors.outline,
    fontWeight: '500',
  },
  chipLabelSelected: {
    color: colors.primaryContainer,
    fontWeight: '700',
  },
  chipCountPill: {
    width: 18,
    height: 18,
    borderRadius: 9,
    backgroundColor: colors.surfaceContainerLow,
    alignItems: 'center',
    justifyContent: 'center',
  },
  chipCountPillSelected: {
    backgroundColor: colors.primaryContainer,
  },
  chipCountText: {
    fontSize: 10,
    fontWeight: '600',
    color: colors.outline,
  },
  chipCountTextSelected: {
    color: colors.surfaceContainerLowest,
    fontWeight: '700',
  },
  alertCard: {
    backgroundColor: colors.surfaceContainerLowest,
    borderRadius: radii.xl,
    padding: spacing.md,
    borderWidth: 1,
    borderColor: colors.border,
    position: 'relative',
    overflow: 'hidden',
  },
  amberAccentCard: {
    borderLeftWidth: 4,
    borderLeftColor: colors.warning,
  },
  accentBarAmber: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    height: 4,
    backgroundColor: colors.warning,
  },
  alertCardTop: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: spacing.xs,
  },
  badgeRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  alertIconSquare: {
    width: 32,
    height: 32,
    borderRadius: radii.md,
    backgroundColor: colors.surfaceContainerLow,
    alignItems: 'center',
    justifyContent: 'center',
  },
  categoryBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: radii.full,
    backgroundColor: colors.surfaceContainerLow,
  },
  pulseDot: {
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: colors.primary,
  },
  categoryBadgeText: {
    fontSize: typography.labelSM.fontSize,
    fontWeight: '600',
    color: colors.primary,
  },
  timeAgoText: {
    fontSize: typography.labelSM.fontSize,
    color: colors.outline,
  },
  alertTitle: {
    fontSize: typography.headlineMD.fontSize,
    fontWeight: '700',
    color: colors.onSurface,
    marginTop: spacing.xs,
  },
  metaRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    marginTop: 4,
    marginBottom: spacing.sm,
  },
  metaTime: {
    fontSize: typography.labelMD.fontSize,
    fontWeight: '500',
    color: colors.onSurface,
  },
  metaSeverity: {
    fontSize: typography.bodySM.fontSize,
    color: colors.outline,
  },
  alertExplanation: {
    fontSize: typography.bodyMD.fontSize,
    color: colors.onSurfaceVariant,
    lineHeight: 20,
    marginBottom: spacing.md,
  },
  recommendationBox: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: spacing.sm,
    backgroundColor: colors.surfaceContainerLow,
    borderRadius: radii.lg,
    padding: spacing.sm,
    borderWidth: 1,
    borderColor: colors.border,
  },
  recTextCol: {
    flex: 1,
  },
  recLabel: {
    fontSize: 10,
    fontWeight: '700',
    color: colors.primary,
    letterSpacing: 0.5,
    textTransform: 'uppercase',
  },
  recContent: {
    fontSize: typography.bodySM.fontSize,
    color: colors.onSurface,
    marginTop: 2,
    lineHeight: 18,
  },
  guaranteeBox: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: spacing.sm,
    backgroundColor: colors.surfaceContainerLow,
    borderRadius: radii.xl,
    padding: spacing.md,
    borderWidth: 1,
    borderStyle: 'dashed',
    borderColor: colors.outlineVariant,
  },
  guaranteeIconCircle: {
    width: 32,
    height: 32,
    borderRadius: 16,
    backgroundColor: colors.surfaceContainer,
    alignItems: 'center',
    justifyContent: 'center',
  },
  guaranteeTextCol: {
    flex: 1,
  },
  guaranteeTitle: {
    fontSize: typography.labelMD.fontSize,
    fontWeight: '700',
    color: colors.onSurface,
  },
  guaranteeDesc: {
    fontSize: typography.bodySM.fontSize,
    color: colors.onSurfaceVariant,
    marginTop: 2,
    lineHeight: 18,
  },
});

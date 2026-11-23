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
import Svg, { Rect, Line, Circle, Text as SvgText, G } from 'react-native-svg';
import { useRouter } from 'expo-router';
import { colors, radii, spacing, typography } from '@/theme';
import { BottomNav } from '@/components/bottom-nav';
import { api } from '@/services/api';

export default function HistoryScreen() {
  const router = useRouter();
  const [temporalRes, setTemporalRes] = useState<'Daily' | 'Weekly' | 'Monthly' | 'Yearly'>('Weekly');
  const [financials, setFinancials] = useState<any>(null);

  useEffect(() => {
    async function loadData() {
      try {
        const data = await api.getFinancials('INST_PUD_001');
        if (data) setFinancials(data);
      } catch (e) {
        console.warn('History fetch error:', e);
      }
    }
    loadData();
  }, []);

  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar style="dark" />

      {/* Top App Bar Navigation Header */}
      <View style={styles.header}>
        <View style={styles.headerLeft}>
          <TouchableOpacity
            style={styles.backButton}
            onPress={() => router.back()}
            activeOpacity={0.7}>
            <MaterialIcons name="arrow-back" size={22} color={colors.onSurface} />
          </TouchableOpacity>
          <View>
            <Text style={styles.headerTitle}>Generation History</Text>
          </View>
        </View>

        <View style={styles.headerRight}>
          <TouchableOpacity style={styles.datePickerBtn} activeOpacity={0.7}>
            <MaterialIcons name="calendar-today" size={15} color={colors.primary} />
            <Text style={styles.datePickerText}>Oct 2024</Text>
            <MaterialIcons name="expand-more" size={14} color={colors.outline} />
          </TouchableOpacity>
          <TouchableOpacity style={styles.exportBtn} activeOpacity={0.7}>
            <MaterialIcons name="download" size={18} color={colors.primary} />
          </TouchableOpacity>
        </View>
      </View>

      <ScrollView
        style={styles.scrollArea}
        contentContainerStyle={styles.scrollContent}
        showsVerticalScrollIndicator={false}>

        {/* Temporal Resolution Selector */}
        <View style={styles.resolutionContainer}>
          {(['Daily', 'Weekly', 'Monthly', 'Yearly'] as const).map((mode) => (
            <TouchableOpacity
              key={mode}
              style={[
                styles.resolutionBtn,
                temporalRes === mode && styles.resolutionBtnActive,
              ]}
              onPress={() => setTemporalRes(mode)}
              activeOpacity={0.8}>
              <Text
                style={[
                  styles.resolutionBtnText,
                  temporalRes === mode && styles.resolutionBtnTextActive,
                ]}>
                {mode}
              </Text>
            </TouchableOpacity>
          ))}
        </View>

        {/* Section 1: Summary Metric Highlights Bento Grid */}
        <View style={styles.card}>
          <View style={styles.monthOutputRow}>
            <View style={styles.monthOutputLeft}>
              <View style={styles.iconSquare}>
                <MaterialIcons name="bolt" size={18} color={colors.primary} />
              </View>
              <View>
                <Text style={styles.metricSublabel}>Month-to-Date Output</Text>
                <Text style={styles.monthMetricBig}>
                  842.6 <Text style={styles.monthMetricUnit}>kWh</Text>
                </Text>
              </View>
            </View>
            <View style={styles.growthBadge}>
              <View style={styles.growthDot} />
              <Text style={styles.growthBadgeText}>+11.4% vs Sep</Text>
            </View>
          </View>

          <View style={styles.twoColumnGrid}>
            <View style={styles.subMetricBox}>
              <View style={styles.subMetricTop}>
                <Text style={styles.subMetricLabel}>Performance (PR)</Text>
                <MaterialIcons name="speed" size={14} color={colors.primary} />
              </View>
              <Text style={styles.subMetricValue}>88.4%</Text>
              <Text style={styles.benchmarkText}>Benchmark: 85.0%</Text>
            </View>

            <View style={styles.subMetricBox}>
              <View style={styles.subMetricTop}>
                <Text style={styles.subMetricLabel}>Model Precision</Text>
                <MaterialIcons name="auto-graph" size={14} color={colors.primary} />
              </View>
              <Text style={[styles.subMetricValue, { color: colors.primary }]}>96.2%</Text>
              <Text style={styles.benchmarkText}>Variance ±0.8 kWh</Text>
            </View>
          </View>

          {/* Economic Savings Banner */}
          <View style={styles.savingsBanner}>
            <View style={styles.savingsBannerLeft}>
              <View style={styles.savingsIconBox}>
                <MaterialIcons name="savings" size={18} color={colors.onSecondaryContainer} />
              </View>
              <View>
                <Text style={styles.savingsTitle}>
                  Total Utility Savings <Text style={styles.rateSub}>@ ₹7.00/unit</Text>
                </Text>
                <Text style={styles.savingsAmount}>₹5,898</Text>
              </View>
            </View>
            <MaterialIcons name="chevron-right" size={20} color={colors.outline} />
          </View>
        </View>

        {/* Section 2: Weekly Telemetry Profile */}
        <View style={styles.card}>
          <View style={styles.chartHeader}>
            <View>
              <Text style={styles.cardHeaderTitle}>Weekly Telemetry Profile</Text>
              <Text style={styles.chartSubtitle}>Target baseline pinned at 24.0 kWh/day</Text>
            </View>
            <MaterialIcons name="insights" size={20} color={colors.outline} />
          </View>

          {/* Legend */}
          <View style={styles.chartLegendRow}>
            <View style={styles.legendPair}>
              <View style={styles.legendColorBox} />
              <Text style={styles.legendLabelText}>Actual Energy (kWh)</Text>
            </View>
            <View style={styles.legendPair}>
              <View style={styles.legendDashLine} />
              <Text style={styles.legendLabelText}>Target Baseline (24 kWh)</Text>
            </View>
          </View>

          {/* Bar Chart Canvas */}
          <View style={styles.barChartContainer}>
            <Svg width="100%" height={170} viewBox="0 0 340 170">
              {/* Horizontal gridlines */}
              <Line x1="24" y1="20" x2="330" y2="20" stroke="#E6EAE8" strokeDasharray="2 2" strokeWidth="1" />
              <SvgText x="5" y="24" fill={colors.tertiary} fontSize="10">30</SvgText>

              <Line x1="24" y1="60" x2="330" y2="60" stroke="#E6EAE8" strokeDasharray="2 2" strokeWidth="1" />
              <SvgText x="5" y="64" fill={colors.tertiary} fontSize="10">25</SvgText>

              {/* Baseline at 24 kWh */}
              <Line x1="24" y1="68" x2="330" y2="68" stroke={colors.outline} strokeDasharray="4 4" strokeWidth="1.5" />
              <SvgText x="5" y="72" fill={colors.tertiary} fontSize="10">24</SvgText>

              <Line x1="24" y1="108" x2="330" y2="108" stroke="#E6EAE8" strokeDasharray="2 2" strokeWidth="1" />
              <SvgText x="5" y="112" fill={colors.tertiary} fontSize="10">20</SvgText>

              <Line x1="24" y1="145" x2="330" y2="145" stroke="#BDCAC0" strokeWidth="1" />
              <SvgText x="5" y="148" fill={colors.tertiary} fontSize="10">0</SvgText>

              {/* Mon Bar (24.2 kWh) */}
              <Rect x="36" y="45" width="26" height="100" rx="4" fill={colors.primaryContainer} />
              <SvgText x="49" y="160" fill={colors.onSurfaceVariant} fontSize="11" textAnchor="middle">Mon</SvgText>

              {/* Tue Bar (26.1 kWh) - Peak Highlight with reticle */}
              <Line x1="87" y1="20" x2="87" y2="145" stroke={colors.primary} strokeDasharray="2 2" strokeWidth="1" opacity={0.3} />
              <Rect x="74" y="37" width="26" height="108" rx="4" fill={colors.primary} />
              <Circle cx="87" cy="37" r="3" fill={colors.secondaryContainer} />
              <SvgText x="87" y="160" fill={colors.primary} fontSize="11" fontWeight="700" textAnchor="middle">Tue</SvgText>

              {/* Wed Bar (23.8 kWh) */}
              <Rect x="112" y="47" width="26" height="98" rx="4" fill={colors.primaryContainer} />
              <SvgText x="125" y="160" fill={colors.onSurfaceVariant} fontSize="11" textAnchor="middle">Wed</SvgText>

              {/* Thu Bar (25.5 kWh) */}
              <Rect x="150" y="40" width="26" height="105" rx="4" fill={colors.primaryContainer} />
              <SvgText x="163" y="160" fill={colors.onSurfaceVariant} fontSize="11" textAnchor="middle">Thu</SvgText>

              {/* Fri Bar (24.6 kWh) */}
              <Rect x="188" y="44" width="26" height="101" rx="4" fill={colors.primaryContainer} />
              <SvgText x="201" y="160" fill={colors.onSurfaceVariant} fontSize="11" textAnchor="middle">Fri</SvgText>

              {/* Sat Bar (21.0 kWh) */}
              <Rect x="226" y="59" width="26" height="86" rx="4" fill={colors.primaryContainer} />
              <SvgText x="239" y="160" fill={colors.onSurfaceVariant} fontSize="11" textAnchor="middle">Sat</SvgText>

              {/* Sun Bar (Today - 22.4 kWh) */}
              <Rect x="264" y="53" width="26" height="92" rx="4" fill={colors.secondary} />
              <Rect x="254" y="150" width="46" height="16" rx="8" fill={colors.secondaryContainer} />
              <SvgText x="277" y="162" fill={colors.onSecondaryContainer} fontSize="10" fontWeight="700" textAnchor="middle">Today</SvgText>

              {/* Callout tooltip above Tuesday */}
              <G transform="translate(56, 2)">
                <Rect x="0" y="0" width="62" height="18" rx="4" fill={colors.onSurface} opacity={0.9} />
                <SvgText x="31" y="12" fill="#fff" fontSize="8" fontWeight="700" textAnchor="middle">Tue: 26.1 kWh</SvgText>
              </G>
            </Svg>
          </View>

          <View style={styles.weeklySummaryRow}>
            <Text style={styles.weeklyTotalText}>
              Weekly Production: <Text style={styles.boldText}>167.6 kWh</Text>
            </Text>
            <View style={styles.targetIndexBadge}>
              <MaterialIcons name="trending-up" size={14} color={colors.primary} />
              <Text style={styles.targetIndexText}>+3.8% target index</Text>
            </View>
          </View>
        </View>

        {/* Section 3: Historical Insights & Environmental Impact */}
        <View style={styles.card}>
          <Text style={styles.cardHeaderTitle}>Telemetry Insights & Impact</Text>

          {/* Metric 1: CO2 Emissions Offset */}
          <View style={styles.impactCard}>
            <View style={styles.impactIconBox}>
              <MaterialIcons name="eco" size={20} color={colors.onSecondaryContainer} />
            </View>
            <View style={styles.impactRight}>
              <View style={styles.impactHeader}>
                <Text style={styles.impactTitle}>CO₂ Emissions Offset</Text>
                <View style={styles.verifiedTag}>
                  <Text style={styles.verifiedTagText}>Verified</Text>
                </View>
              </View>
              <Text style={styles.impactMetric}>
                690 kg <Text style={styles.impactMetricSub}>CO₂ equivalent</Text>
              </Text>
              <Text style={styles.impactExplanation}>
                Equivalent to planting ~33 mature urban trees
              </Text>
            </View>
          </View>

          {/* Metric 2: Self-Consumption Breakdown */}
          <View style={styles.distributionBox}>
            <View style={styles.distribHeader}>
              <View style={styles.distribTitleRow}>
                <MaterialIcons name="electric-meter" size={17} color={colors.primary} />
                <Text style={styles.impactTitle}>Energy Distribution Profile</Text>
              </View>
              <Text style={styles.meterSubtext}>BESCOM Bidirectional</Text>
            </View>

            {/* Split Progress Bar */}
            <View style={styles.splitBar}>
              <View style={[styles.splitBarFill, { width: '74%', backgroundColor: colors.primary }]} />
              <View style={[styles.splitBarFill, { width: '26%', backgroundColor: colors.success }]} />
            </View>

            <View style={styles.splitLabels}>
              <View style={styles.splitLegendItem}>
                <View style={[styles.splitDot, { backgroundColor: colors.primary }]} />
                <Text style={styles.splitLabelText}>74% On-site self-consumption</Text>
              </View>
              <View style={styles.splitLegendItem}>
                <View style={[styles.splitDot, { backgroundColor: colors.success }]} />
                <Text style={styles.splitLabelText}>26% Net-metered export</Text>
              </View>
            </View>
          </View>

          {/* Metric 3: Historical Peak Output */}
          <View style={styles.peakRecordBox}>
            <View style={styles.peakRecordLeft}>
              <View style={styles.peakIconBox}>
                <MaterialIcons name="wb-sunny" size={20} color={colors.primary} />
              </View>
              <View>
                <Text style={styles.metricSublabel}>Historical Peak Output</Text>
                <Text style={styles.peakDate}>Tuesday, 15 Oct</Text>
              </View>
            </View>
            <View style={styles.peakRight}>
              <Text style={styles.peakEnergyVal}>
                28.4 <Text style={styles.peakEnergyUnit}>kWh</Text>
              </Text>
              <View style={styles.peakPill}>
                <Text style={styles.peakPillText}>Peak Irradiance</Text>
              </View>
            </View>
          </View>
        </View>

        {/* Section 4: Calibration Note */}
        <View style={styles.calibrationNotice}>
          <MaterialIcons name="verified-user" size={18} color={colors.outline} />
          <Text style={styles.calibrationText}>
            All readings calibrated from verified smart bidirectional meter and localized irradiance telemetry. Micro-inverter firmware synced at 5-minute sampling rates.
          </Text>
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
  headerRight: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  datePickerBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.outlineVariant,
    backgroundColor: colors.surfaceContainerLowest,
  },
  datePickerText: {
    fontSize: typography.labelSM.fontSize,
    fontWeight: '600',
    color: colors.onSurface,
  },
  exportBtn: {
    width: 36,
    height: 36,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.outlineVariant,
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
  resolutionContainer: {
    flexDirection: 'row',
    backgroundColor: colors.surfaceContainerLow,
    borderRadius: radii.lg,
    padding: 3,
    borderWidth: 1,
    borderColor: colors.border,
    gap: 4,
  },
  resolutionBtn: {
    flex: 1,
    paddingVertical: 6,
    borderRadius: radii.md,
    alignItems: 'center',
  },
  resolutionBtnActive: {
    backgroundColor: colors.primaryContainer,
  },
  resolutionBtnText: {
    fontSize: typography.labelMD.fontSize,
    color: colors.onSurfaceVariant,
    fontWeight: '500',
  },
  resolutionBtnTextActive: {
    color: colors.onPrimary,
    fontWeight: '700',
  },
  card: {
    backgroundColor: colors.surfaceContainerLowest,
    borderRadius: radii.xl,
    padding: spacing.md,
    borderWidth: 1,
    borderColor: colors.border,
    gap: spacing.md,
  },
  monthOutputRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingBottom: spacing.sm,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  monthOutputLeft: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  iconSquare: {
    width: 34,
    height: 34,
    borderRadius: radii.md,
    backgroundColor: colors.surfaceContainerLow,
    alignItems: 'center',
    justifyContent: 'center',
  },
  metricSublabel: {
    fontSize: 10,
    fontWeight: '600',
    color: colors.outline,
    textTransform: 'uppercase',
    letterSpacing: 0.5,
  },
  monthMetricBig: {
    fontSize: typography.metricLarge.fontSize,
    fontWeight: '800',
    color: colors.onSurface,
  },
  monthMetricUnit: {
    fontSize: typography.bodyMD.fontSize,
    color: colors.outline,
    fontWeight: '400',
  },
  growthBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: colors.secondaryContainer,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: radii.full,
  },
  growthDot: {
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: colors.primaryContainer,
  },
  growthBadgeText: {
    fontSize: typography.labelSM.fontSize,
    fontWeight: '600',
    color: colors.onSecondaryContainer,
  },
  twoColumnGrid: {
    flexDirection: 'row',
    gap: spacing.sm,
  },
  subMetricBox: {
    flex: 1,
    backgroundColor: colors.surfaceContainerLow,
    borderRadius: radii.lg,
    padding: spacing.sm,
    borderWidth: 1,
    borderColor: colors.border,
  },
  subMetricTop: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 4,
  },
  subMetricLabel: {
    fontSize: typography.labelSM.fontSize,
    color: colors.onSurfaceVariant,
    fontWeight: '500',
  },
  subMetricValue: {
    fontSize: typography.headlineMD.fontSize,
    fontWeight: '700',
    color: colors.onSurface,
  },
  benchmarkText: {
    fontSize: typography.bodySM.fontSize,
    color: colors.outline,
    marginTop: 2,
  },
  savingsBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: colors.surfaceContainerLow,
    borderRadius: radii.lg,
    padding: spacing.sm,
    borderWidth: 1,
    borderColor: colors.border,
  },
  savingsBannerLeft: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  savingsIconBox: {
    width: 34,
    height: 34,
    borderRadius: radii.md,
    backgroundColor: colors.secondaryContainer,
    alignItems: 'center',
    justifyContent: 'center',
  },
  savingsTitle: {
    fontSize: typography.bodySM.fontSize,
    color: colors.onSurfaceVariant,
    fontWeight: '500',
  },
  rateSub: {
    fontSize: 10,
    color: colors.outline,
  },
  savingsAmount: {
    fontSize: typography.headlineMD.fontSize,
    fontWeight: '700',
    color: colors.primary,
  },
  chartHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
  },
  cardHeaderTitle: {
    fontSize: typography.headlineMD.fontSize,
    fontWeight: '700',
    color: colors.onSurface,
  },
  chartSubtitle: {
    fontSize: typography.bodySM.fontSize,
    color: colors.outline,
    marginTop: 2,
  },
  chartLegendRow: {
    flexDirection: 'row',
    gap: spacing.md,
    paddingBottom: spacing.xs,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  legendPair: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  legendColorBox: {
    width: 10,
    height: 10,
    backgroundColor: colors.primaryContainer,
    borderRadius: 2,
  },
  legendDashLine: {
    width: 14,
    height: 2,
    borderTopWidth: 2,
    borderStyle: 'dashed',
    borderColor: colors.outline,
  },
  legendLabelText: {
    fontSize: typography.labelSM.fontSize,
    color: colors.onSurfaceVariant,
  },
  barChartContainer: {
    width: '100%',
    height: 170,
  },
  weeklySummaryRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingTop: spacing.xs,
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
  weeklyTotalText: {
    fontSize: typography.bodySM.fontSize,
    color: colors.outline,
  },
  boldText: {
    fontWeight: '700',
    color: colors.onSurface,
  },
  targetIndexBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 2,
  },
  targetIndexText: {
    fontSize: typography.labelSM.fontSize,
    fontWeight: '600',
    color: colors.primary,
  },
  impactCard: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: spacing.sm,
    backgroundColor: colors.surfaceContainerLow,
    borderRadius: radii.lg,
    padding: spacing.sm,
    borderWidth: 1,
    borderColor: colors.border,
  },
  impactIconBox: {
    width: 38,
    height: 38,
    borderRadius: radii.md,
    backgroundColor: colors.secondaryContainer,
    alignItems: 'center',
    justifyContent: 'center',
  },
  impactRight: {
    flex: 1,
  },
  impactHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  impactTitle: {
    fontSize: typography.labelMD.fontSize,
    fontWeight: '700',
    color: colors.onSurface,
  },
  verifiedTag: {
    backgroundColor: colors.surfaceContainer,
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: radii.full,
  },
  verifiedTagText: {
    fontSize: 10,
    color: colors.tertiary,
    fontWeight: '600',
  },
  impactMetric: {
    fontSize: typography.headlineMD.fontSize,
    fontWeight: '700',
    color: colors.primary,
    marginTop: 2,
  },
  impactMetricSub: {
    fontSize: typography.bodySM.fontSize,
    fontWeight: '400',
    color: colors.onSurfaceVariant,
  },
  impactExplanation: {
    fontSize: typography.bodySM.fontSize,
    color: colors.outline,
    marginTop: 2,
  },
  distributionBox: {
    backgroundColor: colors.surfaceContainerLow,
    borderRadius: radii.lg,
    padding: spacing.sm,
    borderWidth: 1,
    borderColor: colors.border,
    gap: spacing.xs,
  },
  distribHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  distribTitleRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  meterSubtext: {
    fontSize: typography.labelSM.fontSize,
    color: colors.outline,
  },
  splitBar: {
    flexDirection: 'row',
    height: 12,
    borderRadius: radii.full,
    overflow: 'hidden',
    backgroundColor: colors.surfaceContainer,
  },
  splitBarFill: {
    height: '100%',
  },
  splitLabels: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    marginTop: 2,
  },
  splitLegendItem: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  splitDot: {
    width: 6,
    height: 6,
    borderRadius: 3,
  },
  splitLabelText: {
    fontSize: 11,
    color: colors.onSurfaceVariant,
  },
  peakRecordBox: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    backgroundColor: colors.surfaceContainerLow,
    borderRadius: radii.lg,
    padding: spacing.sm,
    borderWidth: 1,
    borderColor: colors.border,
  },
  peakRecordLeft: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  peakIconBox: {
    width: 36,
    height: 36,
    borderRadius: radii.md,
    backgroundColor: colors.surface,
    alignItems: 'center',
    justifyContent: 'center',
  },
  peakDate: {
    fontSize: typography.labelMD.fontSize,
    fontWeight: '700',
    color: colors.onSurface,
  },
  peakRight: {
    alignItems: 'flex-end',
  },
  peakEnergyVal: {
    fontSize: typography.headlineMD.fontSize,
    fontWeight: '700',
    color: colors.primary,
  },
  peakEnergyUnit: {
    fontSize: typography.bodySM.fontSize,
    fontWeight: '400',
    color: colors.outline,
  },
  peakPill: {
    backgroundColor: colors.secondaryContainer,
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: radii.sm,
    marginTop: 2,
  },
  peakPillText: {
    fontSize: 10,
    fontWeight: '600',
    color: colors.onSecondaryContainer,
  },
  calibrationNotice: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: spacing.sm,
    backgroundColor: colors.surfaceContainerLow,
    borderRadius: radii.lg,
    padding: spacing.sm,
    borderWidth: 1,
    borderColor: colors.border,
  },
  calibrationText: {
    flex: 1,
    fontSize: typography.bodySM.fontSize,
    color: colors.tertiary,
    lineHeight: 18,
  },
});

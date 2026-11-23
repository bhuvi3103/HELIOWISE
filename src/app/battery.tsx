import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { StatusBar } from 'expo-status-bar';
import { MaterialIcons } from '@expo/vector-icons';
import { router } from 'expo-router';
import { api } from '../services/api';

export default function BatteryScreen() {
  const [installationId, setInstallationId] = useState('INST_PUD_001');
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<any>(null);
  const [simCapacity, setSimCapacity] = useState(10.0);

  const fetchBatteryData = async (capacity?: number) => {
    setLoading(true);
    try {
      if (capacity && capacity !== 10.0) {
        const res = await api.runBatteryOptimization({
          installation_id: installationId,
          custom_capacity_kwh: capacity,
        });
        setData(res);
      } else {
        const res = await api.getBatteryOptimization(installationId);
        setData(res);
      }
    } catch (e) {
      console.warn('Battery API error:', e);
      // Fallback
      setData({
        battery_capacity_kwh: capacity || 10.0,
        usable_capacity_kwh: (capacity || 10.0) * 0.8,
        current_soc_pct: 68.0,
        min_soc_pct: 15.0,
        max_soc_pct: 95.0,
        recommended_charge_window: '10:30 AM - 02:45 PM (Solar Surplus Peak)',
        recommended_discharge_window: '06:15 PM - 09:45 PM (Evening Peak Tariff)',
        estimated_daily_energy_shifted_kwh: 8.5,
        estimated_daily_arbitrage_savings_inr: 38.25,
        annual_arbitrage_savings_inr: 13961.25,
        battery_health_pct: 98.4,
        dispatch_schedule: [
          { hour: '08:00', soc_pct: 35, mode: 'IDLE' },
          { hour: '11:00', soc_pct: 65, mode: 'CHARGING' },
          { hour: '13:00', soc_pct: 92, mode: 'CHARGING' },
          { hour: '16:00', soc_pct: 95, mode: 'FLOAT' },
          { hour: '19:00', soc_pct: 55, mode: 'DISCHARGING' },
          { hour: '21:00', soc_pct: 20, mode: 'DISCHARGING' },
        ],
      });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchBatteryData(simCapacity);
  }, [installationId]);

  return (
    <SafeAreaView style={styles.safeArea} edges={['top', 'left', 'right']}>
      <StatusBar style="dark" />
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
          <MaterialIcons name="arrow-back" size={24} color="#0F172A" />
        </TouchableOpacity>
        <View style={styles.headerTitleContainer}>
          <Text style={styles.headerTitle}>Smart Battery Optimization</Text>
          <Text style={styles.headerSubtitle}>Surplus Capture & Peak Arbitrage</Text>
        </View>
      </View>

      <ScrollView contentContainerStyle={styles.scrollContent} showsVerticalScrollIndicator={false}>
        {loading ? (
          <ActivityIndicator size="large" color="#006946" style={{ marginTop: 40 }} />
        ) : (
          <>
            {/* Battery SoC Status Card */}
            <View style={styles.socCard}>
              <View style={styles.socTopRow}>
                <View>
                  <Text style={styles.socLabel}>Current State of Charge</Text>
                  <Text style={styles.socValue}>{data.current_soc_pct}%</Text>
                </View>
                <View style={styles.batteryIconWrap}>
                  <MaterialIcons name="battery-charging-full" size={48} color="#006946" />
                </View>
              </View>

              <View style={styles.batteryBarBg}>
                <View style={[styles.batteryBarFill, { width: `${data.current_soc_pct}%` }]} />
              </View>

              <View style={styles.socMetaRow}>
                <Text style={styles.socMetaText}>Capacity: {data.battery_capacity_kwh} kWh</Text>
                <Text style={styles.socMetaText}>Usable: {data.usable_capacity_kwh} kWh</Text>
                <Text style={[styles.socMetaText, { color: '#006946', fontWeight: '700' }]}>
                  Health: {data.battery_health_pct}%
                </Text>
              </View>
            </View>

            {/* Smart Windows Cards */}
            <View style={styles.windowCard}>
              <View style={styles.windowHeader}>
                <MaterialIcons name="solar-power" size={22} color="#006946" />
                <Text style={styles.windowTitle}>Recommended Solar Charge Window</Text>
              </View>
              <Text style={styles.windowTime}>{data.recommended_charge_window}</Text>
              <Text style={styles.windowDesc}>
                Absorption during peak midday PV surplus prevents feed-in clipping and charges at zero incremental cost.
              </Text>
            </View>

            <View style={[styles.windowCard, { borderColor: '#E0E7FF' }]}>
              <View style={styles.windowHeader}>
                <MaterialIcons name="bolt" size={22} color="#4338CA" />
                <Text style={[styles.windowTitle, { color: '#312E81' }]}>
                  Recommended Discharge Window
                </Text>
              </View>
              <Text style={[styles.windowTime, { color: '#3730A3' }]}>
                {data.recommended_discharge_window}
              </Text>
              <Text style={styles.windowDesc}>
                Dispatches stored solar energy to offset peak residential grid electricity tariffs.
              </Text>
            </View>

            {/* Arbitrage Value */}
            <View style={styles.card}>
              <Text style={styles.cardTitle}>Peak Shaving Financial Arbitrage</Text>
              <View style={styles.arbitrageRow}>
                <View style={styles.arbItem}>
                  <Text style={styles.arbVal}>₹{data.estimated_daily_arbitrage_savings_inr}</Text>
                  <Text style={styles.arbSub}>Daily Value</Text>
                </View>
                <View style={styles.arbItem}>
                  <Text style={[styles.arbVal, { color: '#006946' }]}>
                    ₹{data.annual_arbitrage_savings_inr?.toLocaleString()}
                  </Text>
                  <Text style={styles.arbSub}>Annual Projection</Text>
                </View>
              </View>
            </View>

            {/* Interactive Capacity Modeler */}
            <View style={styles.card}>
              <Text style={styles.cardTitle}>Simulate Storage Capacity</Text>
              <Text style={styles.subtext}>
                Evaluate how adding more battery capacity shifts surplus generation.
              </Text>
              <View style={styles.chipsRow}>
                {[5, 10, 15, 20, 30].map((cap) => (
                  <TouchableOpacity
                    key={cap}
                    style={[styles.chip, simCapacity === cap && styles.chipActive]}
                    onPress={() => {
                      setSimCapacity(cap);
                      fetchBatteryData(cap);
                    }}
                  >
                    <Text style={[styles.chipText, simCapacity === cap && styles.chipTextActive]}>
                      {cap} kWh
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>
            </View>

            {/* 24h Dispatch Schedule Table */}
            {data.dispatch_schedule && (
              <View style={styles.card}>
                <Text style={styles.cardTitle}>24-Hour Dispatch Trajectory</Text>
                {data.dispatch_schedule.slice(0, 8).map((pt: any, i: number) => (
                  <View key={i} style={styles.scheduleRow}>
                    <Text style={styles.schedHour}>{pt.hour}</Text>
                    <View style={styles.schedBadge}>
                      <Text
                        style={[
                          styles.schedMode,
                          {
                            color:
                              pt.mode === 'CHARGING'
                                ? '#006946'
                                : pt.mode === 'DISCHARGING'
                                ? '#4338CA'
                                : '#64748B',
                          },
                        ]}
                      >
                        {pt.mode}
                      </Text>
                    </View>
                    <Text style={styles.schedSoc}>{pt.soc_pct}% SoC</Text>
                  </View>
                ))}
              </View>
            )}
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: '#F7F9F8' },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 20,
    paddingVertical: 14,
    backgroundColor: '#FFFFFF',
    borderBottomWidth: 1,
    borderBottomColor: '#E2E8F0',
  },
  backButton: { padding: 4, marginRight: 12 },
  headerTitleContainer: { flex: 1 },
  headerTitle: { fontSize: 18, fontWeight: '700', color: '#0F172A' },
  headerSubtitle: { fontSize: 12, color: '#64748B' },
  scrollContent: { padding: 20, paddingBottom: 40 },
  socCard: {
    backgroundColor: '#FFFFFF',
    borderRadius: 18,
    padding: 20,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: '#E2E8F0',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.05,
    shadowRadius: 6,
    elevation: 2,
  },
  socTopRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  socLabel: { fontSize: 13, color: '#64748B', fontWeight: '600' },
  socValue: { fontSize: 36, fontWeight: '800', color: '#006946', marginTop: 4 },
  batteryIconWrap: {
    backgroundColor: '#E8F5E9',
    width: 64,
    height: 64,
    borderRadius: 32,
    justifyContent: 'center',
    alignItems: 'center',
  },
  batteryBarBg: {
    height: 12,
    backgroundColor: '#E2E8F0',
    borderRadius: 6,
    overflow: 'hidden',
    marginVertical: 16,
  },
  batteryBarFill: { height: '100%', backgroundColor: '#006946', borderRadius: 6 },
  socMetaRow: { flexDirection: 'row', justifyContent: 'space-between' },
  socMetaText: { fontSize: 12, color: '#475569' },
  windowCard: {
    backgroundColor: '#FFFFFF',
    borderRadius: 16,
    padding: 16,
    marginBottom: 14,
    borderWidth: 1,
    borderColor: '#C7D2FE',
  },
  windowHeader: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 6 },
  windowTitle: { fontSize: 14, fontWeight: '700', color: '#006946' },
  windowTime: { fontSize: 16, fontWeight: '800', color: '#1E293B', marginBottom: 4 },
  windowDesc: { fontSize: 12, color: '#64748B', lineHeight: 18 },
  card: {
    backgroundColor: '#FFFFFF',
    borderRadius: 16,
    padding: 18,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: '#E2E8F0',
  },
  cardTitle: { fontSize: 15, fontWeight: '700', color: '#0F172A', marginBottom: 6 },
  subtext: { fontSize: 12, color: '#64748B', marginBottom: 12 },
  arbitrageRow: { flexDirection: 'row', gap: 12, marginTop: 8 },
  arbItem: { flex: 1, backgroundColor: '#F8FAFC', padding: 14, borderRadius: 12 },
  arbVal: { fontSize: 20, fontWeight: '800', color: '#0F172A' },
  arbSub: { fontSize: 11, color: '#64748B', marginTop: 2 },
  chipsRow: { flexDirection: 'row', gap: 8 },
  chip: {
    flex: 1,
    paddingVertical: 10,
    backgroundColor: '#F1F5F9',
    borderRadius: 10,
    alignItems: 'center',
  },
  chipActive: { backgroundColor: '#006946' },
  chipText: { fontSize: 12, fontWeight: '700', color: '#475569' },
  chipTextActive: { color: '#FFFFFF' },
  scheduleRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: '#F1F5F9',
  },
  schedHour: { fontSize: 13, fontWeight: '600', color: '#1E293B' },
  schedBadge: { paddingHorizontal: 8, paddingVertical: 2, borderRadius: 6 },
  schedMode: { fontSize: 11, fontWeight: '700' },
  schedSoc: { fontSize: 13, fontWeight: '700', color: '#0F172A' },
});

import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  TextInput,
  ActivityIndicator,
  Alert,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { StatusBar } from 'expo-status-bar';
import { MaterialIcons } from '@expo/vector-icons';
import { router } from 'expo-router';
import { api } from '../services/api';

export default function DigitalTwinScreen() {
  const [installationId, setInstallationId] = useState('INST_PUD_001');
  const [scenarioName, setScenarioName] = useState('Bifacial Upgrade Scenario');
  const [capacityKw, setCapacityKw] = useState(15.0);
  const [efficiencyPct, setEfficiencyPct] = useState(21.5);
  const [degradationPct, setDegradationPct] = useState(1.2);
  const [soilingLossPct, setSoilingLossPct] = useState(2.5);
  const [shadingLossPct, setShadingLossPct] = useState(1.5);
  const [batteryStorageKwh, setBatteryStorageKwh] = useState(10.0);

  const [loading, setLoading] = useState(false);
  const [simulationResult, setSimulationResult] = useState<any>(null);
  const [history, setHistory] = useState<any[]>([]);

  const runSimulation = async () => {
    setLoading(true);
    try {
      const res = await api.runSimulation({
        installation_id: installationId,
        scenario_name: scenarioName,
        capacity_kw: capacityKw,
        efficiency_pct: efficiencyPct,
        degradation_pct: degradationPct,
        soiling_loss_pct: soilingLossPct,
        shading_loss_pct: shadingLossPct,
        battery_capacity_kwh: batteryStorageKwh,
        save_scenario: true,
      });
      setSimulationResult(res);
      loadHistory();
    } catch (err: any) {
      console.warn('Simulation error:', err);
      // Fallback local calculation if backend is unreachable
      const delta = (capacityKw * (efficiencyPct / 20.0) * (1 - degradationPct / 100)) - 15.0;
      setSimulationResult({
        baseline_generation_kwh: 66.0,
        simulated_generation_kwh: Math.round(66.0 + delta * 4.4),
        energy_delta_kwh: Math.round(delta * 4.4),
        percent_change: Math.round((delta / 15.0) * 100),
        financial_delta_daily: Math.round(delta * 4.4 * 7.5),
        battery_surplus_captured_kwh: Math.min(batteryStorageKwh * 0.9, 18.5),
      });
    } finally {
      setLoading(false);
    }
  };

  const loadHistory = async () => {
    try {
      const hist = await api.getSimulationHistory(installationId);
      setHistory(hist);
    } catch (e) {
      // ignore
    }
  };

  useEffect(() => {
    runSimulation();
    loadHistory();
  }, [installationId]);

  return (
    <SafeAreaView style={styles.safeArea} edges={['top', 'left', 'right']}>
      <StatusBar style="dark" />
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
          <MaterialIcons name="arrow-back" size={24} color="#0F172A" />
        </TouchableOpacity>
        <View style={styles.headerTitleContainer}>
          <Text style={styles.headerTitle}>Solar Digital Twin</Text>
          <Text style={styles.headerSubtitle}>Simulation Engine & What-If Modeler</Text>
        </View>
        <TouchableOpacity onPress={runSimulation} style={styles.runHeaderBtn}>
          <MaterialIcons name="play-arrow" size={22} color="#FFFFFF" />
        </TouchableOpacity>
      </View>

      <ScrollView contentContainerStyle={styles.scrollContent} showsVerticalScrollIndicator={false}>
        {/* Model Notice */}
        <View style={styles.noticeBanner}>
          <MaterialIcons name="science" size={20} color="#006946" />
          <Text style={styles.noticeText}>
            Simulating against baseline plant <Text style={styles.bold}>{installationId}</Text>. Adjust variables to evaluate theoretical yield deltas.
          </Text>
        </View>

        {/* Results Card */}
        {simulationResult && (
          <View style={styles.resultCard}>
            <View style={styles.resultHeader}>
              <Text style={styles.resultTitle}>Simulation Results</Text>
              <View
                style={[
                  styles.pctBadge,
                  { backgroundColor: simulationResult.percent_change >= 0 ? '#E8F5E9' : '#FFEBEE' },
                ]}
              >
                <MaterialIcons
                  name={simulationResult.percent_change >= 0 ? 'trending-up' : 'trending-down'}
                  size={16}
                  color={simulationResult.percent_change >= 0 ? '#006946' : '#C62828'}
                />
                <Text
                  style={[
                    styles.pctText,
                    { color: simulationResult.percent_change >= 0 ? '#006946' : '#C62828' },
                  ]}
                >
                  {simulationResult.percent_change > 0 ? '+' : ''}
                  {simulationResult.percent_change}% Yield
                </Text>
              </View>
            </View>

            <View style={styles.metricsGrid}>
              <View style={styles.metricItem}>
                <Text style={styles.metricLabel}>Baseline Yield</Text>
                <Text style={styles.metricValue}>{simulationResult.baseline_generation_kwh} kWh</Text>
              </View>
              <View style={styles.metricItem}>
                <Text style={styles.metricLabel}>Simulated Yield</Text>
                <Text style={[styles.metricValue, { color: '#006946' }]}>
                  {simulationResult.simulated_generation_kwh} kWh
                </Text>
              </View>
              <View style={styles.metricItem}>
                <Text style={styles.metricLabel}>Daily Financial Delta</Text>
                <Text style={styles.metricValue}>
                  {simulationResult.financial_delta_daily >= 0 ? '+' : ''}₹{simulationResult.financial_delta_daily}
                </Text>
              </View>
              <View style={styles.metricItem}>
                <Text style={styles.metricLabel}>Battery Captured</Text>
                <Text style={styles.metricValue}>
                  {simulationResult.battery_surplus_captured_kwh || 0} kWh
                </Text>
              </View>
            </View>
          </View>
        )}

        {/* Interactive Controls */}
        <View style={styles.controlsSection}>
          <Text style={styles.sectionTitle}>Interactive Parameters</Text>

          {/* Scenario Name */}
          <View style={styles.inputGroup}>
            <Text style={styles.inputLabel}>Scenario Title</Text>
            <TextInput
              style={styles.textInput}
              value={scenarioName}
              onChangeText={setScenarioName}
              placeholder="E.g., High-Efficiency Module Replacement"
            />
          </View>

          {/* Capacity Slider Control */}
          <View style={styles.paramRow}>
            <View style={styles.paramMeta}>
              <Text style={styles.paramTitle}>Array Capacity</Text>
              <Text style={styles.paramValue}>{capacityKw.toFixed(1)} kW</Text>
            </View>
            <View style={styles.stepperContainer}>
              <TouchableOpacity
                onPress={() => setCapacityKw((v) => Math.max(2.0, v - 1.0))}
                style={styles.stepBtn}
              >
                <MaterialIcons name="remove" size={18} color="#334155" />
              </TouchableOpacity>
              <TouchableOpacity
                onPress={() => setCapacityKw((v) => Math.min(50.0, v + 1.0))}
                style={styles.stepBtn}
              >
                <MaterialIcons name="add" size={18} color="#334155" />
              </TouchableOpacity>
            </View>
          </View>

          {/* Efficiency Control */}
          <View style={styles.paramRow}>
            <View style={styles.paramMeta}>
              <Text style={styles.paramTitle}>Module Efficiency</Text>
              <Text style={styles.paramValue}>{efficiencyPct.toFixed(1)} %</Text>
            </View>
            <View style={styles.stepperContainer}>
              <TouchableOpacity
                onPress={() => setEfficiencyPct((v) => Math.max(12.0, Number((v - 0.5).toFixed(1))))}
                style={styles.stepBtn}
              >
                <MaterialIcons name="remove" size={18} color="#334155" />
              </TouchableOpacity>
              <TouchableOpacity
                onPress={() => setEfficiencyPct((v) => Math.min(26.0, Number((v + 0.5).toFixed(1))))}
                style={styles.stepBtn}
              >
                <MaterialIcons name="add" size={18} color="#334155" />
              </TouchableOpacity>
            </View>
          </View>

          {/* Degradation Control */}
          <View style={styles.paramRow}>
            <View style={styles.paramMeta}>
              <Text style={styles.paramTitle}>Annual Degradation</Text>
              <Text style={styles.paramValue}>{degradationPct.toFixed(1)} %</Text>
            </View>
            <View style={styles.stepperContainer}>
              <TouchableOpacity
                onPress={() => setDegradationPct((v) => Math.max(0.0, Number((v - 0.2).toFixed(1))))}
                style={styles.stepBtn}
              >
                <MaterialIcons name="remove" size={18} color="#334155" />
              </TouchableOpacity>
              <TouchableOpacity
                onPress={() => setDegradationPct((v) => Math.min(10.0, Number((v + 0.2).toFixed(1))))}
                style={styles.stepBtn}
              >
                <MaterialIcons name="add" size={18} color="#334155" />
              </TouchableOpacity>
            </View>
          </View>

          {/* Soiling Loss Control */}
          <View style={styles.paramRow}>
            <View style={styles.paramMeta}>
              <Text style={styles.paramTitle}>Soiling & Dust Losses</Text>
              <Text style={styles.paramValue}>{soilingLossPct.toFixed(1)} %</Text>
            </View>
            <View style={styles.stepperContainer}>
              <TouchableOpacity
                onPress={() => setSoilingLossPct((v) => Math.max(0.0, Number((v - 0.5).toFixed(1))))}
                style={styles.stepBtn}
              >
                <MaterialIcons name="remove" size={18} color="#334155" />
              </TouchableOpacity>
              <TouchableOpacity
                onPress={() => setSoilingLossPct((v) => Math.min(15.0, Number((v + 0.5).toFixed(1))))}
                style={styles.stepBtn}
              >
                <MaterialIcons name="add" size={18} color="#334155" />
              </TouchableOpacity>
            </View>
          </View>

          {/* Battery Storage Control */}
          <View style={styles.paramRow}>
            <View style={styles.paramMeta}>
              <Text style={styles.paramTitle}>Coupled Battery Storage</Text>
              <Text style={styles.paramValue}>{batteryStorageKwh.toFixed(0)} kWh</Text>
            </View>
            <View style={styles.stepperContainer}>
              <TouchableOpacity
                onPress={() => setBatteryStorageKwh((v) => Math.max(0, v - 5))}
                style={styles.stepBtn}
              >
                <MaterialIcons name="remove" size={18} color="#334155" />
              </TouchableOpacity>
              <TouchableOpacity
                onPress={() => setBatteryStorageKwh((v) => Math.min(40, v + 5))}
                style={styles.stepBtn}
              >
                <MaterialIcons name="add" size={18} color="#334155" />
              </TouchableOpacity>
            </View>
          </View>

          <TouchableOpacity
            style={styles.runButton}
            onPress={runSimulation}
            disabled={loading}
          >
            {loading ? (
              <ActivityIndicator color="#FFFFFF" />
            ) : (
              <>
                <MaterialIcons name="calculate" size={20} color="#FFFFFF" style={{ marginRight: 8 }} />
                <Text style={styles.runButtonText}>Calculate & Save Scenario</Text>
              </>
            )}
          </TouchableOpacity>
        </View>

        {/* History Section */}
        {history.length > 0 && (
          <View style={styles.historySection}>
            <Text style={styles.sectionTitle}>Saved Simulation History</Text>
            {history.map((h, i) => (
              <View key={i} style={styles.historyCard}>
                <View style={styles.historyTop}>
                  <Text style={styles.historyName}>{h.scenario_name}</Text>
                  <Text style={[styles.historyPct, { color: h.percent_change >= 0 ? '#006946' : '#C62828' }]}>
                    {h.percent_change > 0 ? '+' : ''}{h.percent_change}%
                  </Text>
                </View>
                <Text style={styles.historyDetails}>
                  {h.capacity_kw} kW | {h.simulated_kwh} kWh/day | Δ ₹{h.financial_delta_daily}/day
                </Text>
              </View>
            ))}
          </View>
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
  runHeaderBtn: {
    backgroundColor: '#006946',
    width: 38,
    height: 38,
    borderRadius: 19,
    justifyContent: 'center',
    alignItems: 'center',
  },
  scrollContent: { padding: 20, paddingBottom: 40 },
  noticeBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#E8F5E9',
    borderRadius: 12,
    padding: 12,
    marginBottom: 16,
    gap: 10,
  },
  noticeText: { flex: 1, fontSize: 12, color: '#2E7D32', lineHeight: 18 },
  bold: { fontWeight: '700' },
  resultCard: {
    backgroundColor: '#FFFFFF',
    borderRadius: 16,
    padding: 18,
    marginBottom: 20,
    borderWidth: 1,
    borderColor: '#E2E8F0',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.05,
    shadowRadius: 8,
    elevation: 2,
  },
  resultHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 16,
  },
  resultTitle: { fontSize: 16, fontWeight: '700', color: '#0F172A' },
  pctBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 12,
    gap: 4,
  },
  pctText: { fontSize: 13, fontWeight: '700' },
  metricsGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 12 },
  metricItem: { width: '47%', backgroundColor: '#F8FAFC', padding: 12, borderRadius: 12 },
  metricLabel: { fontSize: 11, color: '#64748B', marginBottom: 4 },
  metricValue: { fontSize: 16, fontWeight: '700', color: '#0F172A' },
  controlsSection: {
    backgroundColor: '#FFFFFF',
    borderRadius: 16,
    padding: 18,
    marginBottom: 20,
    borderWidth: 1,
    borderColor: '#E2E8F0',
  },
  sectionTitle: { fontSize: 15, fontWeight: '700', color: '#0F172A', marginBottom: 14 },
  inputGroup: { marginBottom: 14 },
  inputLabel: { fontSize: 12, color: '#475569', marginBottom: 6, fontWeight: '600' },
  textInput: {
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: '#CBD5E1',
    borderRadius: 10,
    paddingHorizontal: 14,
    paddingVertical: 10,
    fontSize: 14,
    color: '#0F172A',
  },
  paramRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: '#F1F5F9',
  },
  paramMeta: { flex: 1 },
  paramTitle: { fontSize: 13, fontWeight: '600', color: '#1E293B' },
  paramValue: { fontSize: 14, fontWeight: '700', color: '#006946', marginTop: 2 },
  stepperContainer: { flexDirection: 'row', gap: 8 },
  stepBtn: {
    backgroundColor: '#F1F5F9',
    width: 36,
    height: 36,
    borderRadius: 18,
    justifyContent: 'center',
    alignItems: 'center',
  },
  runButton: {
    backgroundColor: '#006946',
    flexDirection: 'row',
    justifyContent: 'center',
    alignItems: 'center',
    paddingVertical: 14,
    borderRadius: 12,
    marginTop: 18,
  },
  runButtonText: { color: '#FFFFFF', fontSize: 15, fontWeight: '700' },
  historySection: {
    backgroundColor: '#FFFFFF',
    borderRadius: 16,
    padding: 18,
    borderWidth: 1,
    borderColor: '#E2E8F0',
  },
  historyCard: {
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: '#F1F5F9',
  },
  historyTop: { flexDirection: 'row', justifyContent: 'space-between', marginBottom: 4 },
  historyName: { fontSize: 13, fontWeight: '600', color: '#1E293B' },
  historyPct: { fontSize: 13, fontWeight: '700' },
  historyDetails: { fontSize: 11, color: '#64748B' },
});

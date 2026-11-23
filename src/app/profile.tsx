import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  ScrollView,
  TouchableOpacity,
  Switch,
  StyleSheet,
  SafeAreaView,
  Platform,
  Modal,
  TextInput,
  ActivityIndicator,
  Alert,
} from 'react-native';
import { StatusBar } from 'expo-status-bar';
import { MaterialIcons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { colors, radii, spacing, typography } from '@/theme';
import { BottomNav } from '@/components/bottom-nav';
import { useAuth } from '@/context/auth-context';
import { api } from '@/services/api';

export default function ProfileScreen() {
  const router = useRouter();
  const { user, logout, updateProfile } = useAuth();

  const [pushDrops, setPushDrops] = useState(true);
  const [dailyBriefing, setDailyBriefing] = useState(true);

  // Edit Profile Modal
  const [editModalVisible, setEditModalVisible] = useState(false);
  const [nameInput, setNameInput] = useState(user?.full_name || '');
  const [phoneInput, setPhoneInput] = useState(user?.phone || '');
  const [savingProfile, setSavingProfile] = useState(false);

  // Installation Specs from Backend
  const [installation, setInstallation] = useState<any>(null);

  useEffect(() => {
    if (user) {
      setNameInput(user.full_name);
      setPhoneInput(user.phone || '');
    }
  }, [user]);

  useEffect(() => {
    async function loadSpecs() {
      const instId = user?.primary_installation_id || 'INST_PUD_001';
      try {
        const data = await api.getInstallation(instId);
        setInstallation(data);
      } catch (e) {
        console.warn('Could not load specs:', e);
      }
    }
    loadSpecs();
  }, [user?.primary_installation_id]);

  const handleSaveProfile = async () => {
    if (!nameInput.trim()) {
      Alert.alert('Validation Error', 'Full name cannot be empty.');
      return;
    }

    setSavingProfile(true);
    try {
      await updateProfile({
        full_name: nameInput.trim(),
        phone: phoneInput.trim() || undefined,
      });
      setEditModalVisible(false);
      Alert.alert('Success', 'Profile updated successfully.');
    } catch (e: any) {
      Alert.alert('Error', e.message || 'Failed to update profile.');
    } finally {
      setSavingProfile(false);
    }
  };

  const handleSignOut = async () => {
    Alert.alert('Sign Out', 'Are you sure you want to log out of your HelioWise session?', [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Sign Out',
        style: 'destructive',
        onPress: async () => {
          await logout();
          router.replace('/screens/login');
        },
      },
    ]);
  };

  // Derive user initials
  const initials = user?.full_name
    ? user.full_name
        .trim()
        .split(' ')
        .map((n) => n[0])
        .slice(0, 2)
        .join('')
        .toUpperCase()
    : 'OP';

  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar style="dark" />

      {/* Top Header */}
      <View style={styles.header}>
        <View style={styles.headerLeft}>
          <MaterialIcons name="solar-power" size={24} color={colors.primary} />
          <Text style={styles.headerTitle}>Profile & Installation</Text>
        </View>
        <TouchableOpacity
          style={styles.editBtn}
          onPress={() => setEditModalVisible(true)}
          activeOpacity={0.8}
        >
          <MaterialIcons name="edit" size={15} color={colors.onSecondaryContainer} />
          <Text style={styles.editBtnText}>Edit Details</Text>
        </TouchableOpacity>
      </View>

      <ScrollView
        style={styles.scrollArea}
        contentContainerStyle={styles.scrollContent}
        showsVerticalScrollIndicator={false}
      >
        {/* User Profile Header Card */}
        <View style={styles.card}>
          <View style={styles.profileRow}>
            <View style={styles.avatarCircle}>
              <Text style={styles.avatarText}>{initials}</Text>
            </View>
            <View style={styles.profileDetails}>
              <View style={styles.nameBadgeRow}>
                <Text style={styles.profileName}>{user?.full_name || 'Solar Operator'}</Text>
                <View style={styles.prosumerBadge}>
                  <View style={styles.prosumerDot} />
                  <Text style={styles.prosumerText}>
                    {user?.role ? user.role.toUpperCase() : 'OPERATOR'}
                  </Text>
                </View>
              </View>
              <Text style={styles.profileEmail}>{user?.email || 'operator@heliowise.com'}</Text>
              <View style={styles.idBadge}>
                <MaterialIcons name="badge" size={14} color={colors.onSurfaceVariant} />
                <Text style={styles.idText}>
                  ID: HW-USER-{user?.id ? String(user.id).padStart(4, '0') : '0001'}
                </Text>
              </View>
            </View>
          </View>
        </View>

        {/* 1. Solar Installation Specifications (Bento Architecture) */}
        <View style={styles.card}>
          <View style={styles.sectionTitleRow}>
            <View style={styles.sectionTitleLeft}>
              <View style={styles.iconSquare}>
                <MaterialIcons name="solar-power" size={18} color={colors.primary} />
              </View>
              <View>
                <Text style={styles.specsTitle}>Installation Specs</Text>
                <Text style={styles.specsSub}>
                  {installation?.location_name || 'Rooftop Physical Topology'}
                </Text>
              </View>
            </View>
            <View style={styles.bescomBadge}>
              <MaterialIcons name="verified" size={14} color={colors.primary} />
              <Text style={styles.bescomText}>Grid-Tied</Text>
            </View>
          </View>

          {/* Bento Grid */}
          <View style={styles.capacityTile}>
            <View style={styles.capacityTop}>
              <View style={styles.capacityLabelRow}>
                <MaterialIcons name="bolt" size={15} color={colors.primary} />
                <Text style={styles.tileLabel}>System Capacity</Text>
              </View>
              <View style={styles.moduleCountBadge}>
                <Text style={styles.moduleCountText}>
                  {installation ? `${installation.tracking_type || 'Fixed'} Array` : 'Verified Site'}
                </Text>
              </View>
            </View>
            <View style={styles.capacityValRow}>
              <Text style={styles.capacityNum}>
                {installation ? installation.capacity_kw : 15.0}
              </Text>
              <Text style={styles.capacityUnit}>kWp</Text>
            </View>
            <Text style={styles.capacityDesc}>
              {installation ? installation.module_type : 'Monocrystalline PERC'}
            </Text>
          </View>

          <View style={styles.bentoRow}>
            <View style={styles.bentoCol}>
              <View style={styles.bentoColTop}>
                <MaterialIcons name="explore" size={14} color={colors.primary} />
                <Text style={styles.tileLabel}>Azimuth Orientation</Text>
              </View>
              <Text style={styles.bentoValue}>
                {installation ? `${installation.azimuth_deg}° South` : '180° South'}
              </Text>
              <Text style={styles.bentoSub}>True Solar Path</Text>
            </View>

            <View style={styles.bentoCol}>
              <View style={styles.bentoColTop}>
                <MaterialIcons name="landscape" size={14} color={colors.primary} />
                <Text style={styles.tileLabel}>Array Tilt</Text>
              </View>
              <Text style={styles.bentoValue}>
                {installation ? `${installation.tilt_deg}° Slope` : '13° Slope'}
              </Text>
              <Text style={styles.bentoSub}>Seasonal Optimum</Text>
            </View>
          </View>

          {/* Location & Inverter Rows */}
          <View style={styles.specDetailRow}>
            <MaterialIcons name="location-on" size={20} color={colors.primary} style={{ marginTop: 2 }} />
            <View style={styles.specDetailCol}>
              <Text style={styles.specDetailLabel}>Installation Location</Text>
              <Text style={styles.specDetailMain}>
                {installation ? `${installation.location_name}, ${installation.state}` : 'Puducherry Site'}
              </Text>
              <Text style={styles.specDetailSub}>
                {installation
                  ? `${installation.latitude.toFixed(4)}° N, ${installation.longitude.toFixed(4)}° E`
                  : '11.9348° N, 79.8332° E'}
              </Text>
            </View>
          </View>

          <View style={styles.specDetailRow}>
            <MaterialIcons name="router" size={20} color={colors.primary} style={{ marginTop: 2 }} />
            <View style={styles.specDetailCol}>
              <View style={styles.inverterTop}>
                <Text style={styles.specDetailLabel}>Inverter Telemetry</Text>
                <View style={styles.wifiLiveBadge}>
                  <View style={styles.wifiDot} />
                  <Text style={styles.wifiText}>RS-485 Online</Text>
                </View>
              </View>
              <Text style={styles.specDetailMain}>
                {installation ? `${installation.inverter_capacity_kva} kVA String Inverter` : '12.2 kVA String Inverter'}
              </Text>
              <Text style={styles.specDetailSub}>
                Efficiency: {installation ? `${(installation.inverter_efficiency * 100).toFixed(0)}%` : '97%'} • Polling frequency 10s
              </Text>
            </View>
          </View>
        </View>

        {/* 2. Forecast & Alert Preferences */}
        <View style={styles.card}>
          <View style={styles.sectionTitleRow}>
            <View style={styles.sectionTitleLeft}>
              <View style={styles.iconSquare}>
                <MaterialIcons name="tune" size={18} color={colors.primary} />
              </View>
              <View>
                <Text style={styles.specsTitle}>Forecast & Alert Preferences</Text>
                <Text style={styles.specsSub}>Real-time early warning thresholds</Text>
              </View>
            </View>
          </View>

          <View style={styles.preferenceRow}>
            <View style={styles.prefTextCol}>
              <Text style={styles.prefTitle}>Push Notifications for generation drops</Text>
              <Text style={styles.prefDesc}>Alert if live telemetry diverges from AI forecast</Text>
            </View>
            <Switch
              value={pushDrops}
              onValueChange={setPushDrops}
              trackColor={{ false: colors.outlineVariant, true: colors.primaryContainer }}
              thumbColor="#FFFFFF"
            />
          </View>

          <View style={styles.preferenceRow}>
            <View style={styles.prefTextCol}>
              <Text style={styles.prefTitle}>Daily morning forecast briefing</Text>
              <Text style={styles.prefDesc}>Dispatched daily at 07:00 AM IST</Text>
            </View>
            <Switch
              value={dailyBriefing}
              onValueChange={setDailyBriefing}
              trackColor={{ false: colors.outlineVariant, true: colors.primaryContainer }}
              thumbColor="#FFFFFF"
            />
          </View>
        </View>

        {/* 3. App Support & Sign Out */}
        <View style={styles.card}>
          <View style={styles.versionRow}>
            <View style={styles.supportLinkLeft}>
              <MaterialIcons name="info" size={20} color={colors.onSurfaceVariant} />
              <View>
                <Text style={styles.supportLinkText}>App Version</Text>
                <Text style={styles.versionSub}>HelioWise Mobile v2.0 (Phase 2 Full-Stack)</Text>
              </View>
            </View>
            <View style={styles.buildBadge}>
              <Text style={styles.buildBadgeText}>Build 2026</Text>
            </View>
          </View>

          <TouchableOpacity
            style={styles.signOutBtn}
            onPress={handleSignOut}
            activeOpacity={0.7}
          >
            <MaterialIcons name="logout" size={20} color={colors.error} />
            <Text style={styles.signOutText}>Sign Out Account</Text>
          </TouchableOpacity>
        </View>
      </ScrollView>

      {/* Edit Profile Modal */}
      <Modal
        visible={editModalVisible}
        transparent
        animationType="slide"
        onRequestClose={() => setEditModalVisible(false)}
      >
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Edit Profile Details</Text>
              <TouchableOpacity onPress={() => setEditModalVisible(false)}>
                <MaterialIcons name="close" size={24} color="#64748B" />
              </TouchableOpacity>
            </View>

            <View style={styles.inputGroup}>
              <Text style={styles.inputLabel}>Full Name</Text>
              <TextInput
                style={styles.modalTextInput}
                value={nameInput}
                onChangeText={setNameInput}
                placeholder="Enter your name"
              />
            </View>

            <View style={styles.inputGroup}>
              <Text style={styles.inputLabel}>Phone Number</Text>
              <TextInput
                style={styles.modalTextInput}
                value={phoneInput}
                onChangeText={setPhoneInput}
                placeholder="e.g. +91 98765 43210"
                keyboardType="phone-pad"
              />
            </View>

            <TouchableOpacity
              style={styles.saveBtn}
              onPress={handleSaveProfile}
              disabled={savingProfile}
            >
              {savingProfile ? (
                <ActivityIndicator color="#FFFFFF" />
              ) : (
                <Text style={styles.saveBtnText}>Save Profile Changes</Text>
              )}
            </TouchableOpacity>
          </View>
        </View>
      </Modal>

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
  headerTitle: {
    fontSize: typography.headlineMD.fontSize,
    fontWeight: '700',
    color: colors.onSurface,
  },
  editBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: colors.secondaryContainer,
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: radii.full,
  },
  editBtnText: {
    fontSize: typography.labelMD.fontSize,
    fontWeight: '600',
    color: colors.onSecondaryContainer,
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
    gap: spacing.md,
  },
  profileRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: spacing.md,
  },
  avatarCircle: {
    width: 52,
    height: 52,
    borderRadius: 26,
    backgroundColor: colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
  },
  avatarText: {
    fontSize: typography.headlineMD.fontSize,
    fontWeight: '700',
    color: colors.onPrimary,
  },
  profileDetails: {
    flex: 1,
    gap: 2,
  },
  nameBadgeRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  profileName: {
    fontSize: typography.headlineMD.fontSize,
    fontWeight: '700',
    color: colors.onSurface,
  },
  prosumerBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: colors.surfaceContainerLow,
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: radii.full,
    borderWidth: 1,
    borderColor: colors.border,
  },
  prosumerDot: {
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: colors.primary,
  },
  prosumerText: {
    fontSize: typography.labelSM.fontSize,
    fontWeight: '600',
    color: colors.primary,
  },
  profileEmail: {
    fontSize: typography.bodyMD.fontSize,
    color: colors.onSurfaceVariant,
  },
  idBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: colors.surfaceContainer,
    alignSelf: 'flex-start',
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: radii.sm,
    marginTop: 4,
  },
  idText: {
    fontSize: typography.labelSM.fontSize,
    color: colors.onSurfaceVariant,
    fontFamily: Platform.select({ ios: 'Courier', default: 'monospace' }),
  },
  sectionTitleRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingBottom: spacing.xs,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  sectionTitleLeft: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  iconSquare: {
    width: 32,
    height: 32,
    borderRadius: radii.md,
    backgroundColor: colors.surfaceContainerLow,
    alignItems: 'center',
    justifyContent: 'center',
  },
  specsTitle: {
    fontSize: typography.labelMD.fontSize,
    fontWeight: '700',
    color: colors.onSurface,
  },
  specsSub: {
    fontSize: typography.bodySM.fontSize,
    color: colors.onSurfaceVariant,
  },
  bescomBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 3,
    backgroundColor: colors.surfaceContainerLow,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: radii.full,
    borderWidth: 1,
    borderColor: 'rgba(0, 105, 70, 0.2)',
  },
  bescomText: {
    fontSize: typography.labelSM.fontSize,
    fontWeight: '600',
    color: colors.primary,
  },
  capacityTile: {
    backgroundColor: colors.surfaceContainerLow,
    borderRadius: radii.lg,
    padding: spacing.sm,
    borderWidth: 1,
    borderColor: colors.border,
  },
  capacityTop: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  capacityLabelRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  tileLabel: {
    fontSize: typography.labelSM.fontSize,
    color: colors.onSurfaceVariant,
  },
  moduleCountBadge: {
    backgroundColor: colors.surfaceContainerLowest,
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: radii.sm,
    borderWidth: 1,
    borderColor: colors.border,
  },
  moduleCountText: {
    fontSize: typography.labelSM.fontSize,
    color: colors.onSurface,
  },
  capacityValRow: {
    flexDirection: 'row',
    alignItems: 'baseline',
    gap: 4,
    marginTop: 4,
  },
  capacityNum: {
    fontSize: typography.metricLarge.fontSize,
    fontWeight: '700',
    color: colors.primary,
  },
  capacityUnit: {
    fontSize: typography.headlineMD.fontSize,
    fontWeight: '600',
    color: colors.primary,
  },
  capacityDesc: {
    fontSize: typography.bodySM.fontSize,
    color: colors.onSurfaceVariant,
    marginTop: 2,
  },
  bentoRow: {
    flexDirection: 'row',
    gap: spacing.sm,
  },
  bentoCol: {
    flex: 1,
    backgroundColor: colors.surfaceContainerLowest,
    borderRadius: radii.lg,
    padding: spacing.sm,
    borderWidth: 1,
    borderColor: colors.border,
  },
  bentoColTop: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  bentoValue: {
    fontSize: typography.labelMD.fontSize,
    fontWeight: '700',
    color: colors.onSurface,
    marginTop: 4,
  },
  bentoSub: {
    fontSize: typography.bodySM.fontSize,
    color: colors.onSurfaceVariant,
    marginTop: 2,
  },
  specDetailRow: {
    flexDirection: 'row',
    gap: spacing.sm,
    padding: spacing.sm,
    borderRadius: radii.md,
    backgroundColor: colors.surfaceBright,
    borderWidth: 1,
    borderColor: colors.border,
  },
  specDetailCol: {
    flex: 1,
  },
  specDetailLabel: {
    fontSize: 10,
    fontWeight: '700',
    color: colors.onSurfaceVariant,
    textTransform: 'uppercase',
    letterSpacing: 0.5,
  },
  specDetailMain: {
    fontSize: typography.bodyMD.fontSize,
    fontWeight: '600',
    color: colors.onSurface,
    marginTop: 1,
  },
  specDetailSub: {
    fontSize: typography.bodySM.fontSize,
    color: colors.onSurfaceVariant,
    marginTop: 1,
  },
  inverterTop: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  wifiLiveBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  wifiDot: {
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: colors.primary,
  },
  wifiText: {
    fontSize: typography.labelSM.fontSize,
    color: colors.primary,
    fontWeight: '600',
  },
  preferenceRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: spacing.sm,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  prefTextCol: {
    flex: 1,
    paddingRight: spacing.sm,
  },
  prefTitle: {
    fontSize: typography.bodyMD.fontSize,
    fontWeight: '600',
    color: colors.onSurface,
  },
  prefDesc: {
    fontSize: typography.bodySM.fontSize,
    color: colors.onSurfaceVariant,
    marginTop: 2,
  },
  supportLinkLeft: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  supportLinkText: {
    fontSize: typography.bodyMD.fontSize,
    fontWeight: '600',
    color: colors.onSurface,
  },
  versionRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  versionSub: {
    fontSize: typography.bodySM.fontSize,
    color: colors.onSurfaceVariant,
    marginTop: 1,
  },
  buildBadge: {
    backgroundColor: colors.surfaceContainer,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: radii.sm,
  },
  buildBadgeText: {
    fontSize: typography.labelSM.fontSize,
    color: colors.onSurfaceVariant,
    fontFamily: Platform.select({ ios: 'Courier', default: 'monospace' }),
  },
  signOutBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    paddingVertical: 12,
    borderTopWidth: 1,
    borderTopColor: colors.border,
    marginTop: spacing.xs,
  },
  signOutText: {
    fontSize: typography.labelMD.fontSize,
    fontWeight: '700',
    color: colors.error,
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.45)',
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
    fontSize: 18,
    fontWeight: '700',
    color: '#0F172A',
  },
  inputGroup: {
    marginBottom: 14,
  },
  inputLabel: {
    fontSize: 12,
    fontWeight: '600',
    color: '#475569',
    marginBottom: 6,
  },
  modalTextInput: {
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: '#CBD5E1',
    borderRadius: 10,
    paddingHorizontal: 14,
    paddingVertical: 10,
    fontSize: 14,
    color: '#0F172A',
  },
  saveBtn: {
    backgroundColor: '#006946',
    borderRadius: 12,
    paddingVertical: 14,
    alignItems: 'center',
    marginTop: 10,
  },
  saveBtnText: {
    color: '#FFFFFF',
    fontSize: 14,
    fontWeight: '700',
  },
});
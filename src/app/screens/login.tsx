import React, { useState } from 'react';
import {
  View,
  Text,
  TextInput,
  TouchableOpacity,
  StyleSheet,
  ScrollView,
  ActivityIndicator,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { StatusBar } from 'expo-status-bar';
import { MaterialIcons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { colors, radii, spacing, typography } from '@/theme';
import { useAuth } from '@/context/auth-context';
import { api, setAuthToken } from '@/services/api';
import { storage } from '@/services/storage';

export default function LoginScreen() {
  const router = useRouter();
  const auth = useAuth();
  const login = auth?.login;

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const validateAndLogin = async (e?: string, p?: string) => {
    const targetEmail = (e || email).trim();
    const targetPassword = p || password;

    setErrorMsg(null);
    if (!targetEmail) {
      setErrorMsg('Please enter your email address.');
      return;
    }
    if (!targetEmail.includes('@') || !targetEmail.includes('.')) {
      setErrorMsg('Please enter a valid email address.');
      return;
    }
    if (!targetPassword) {
      setErrorMsg('Please enter your account password.');
      return;
    }

    setLoading(true);
    try {
      if (typeof login === 'function') {
        await login(targetEmail, targetPassword);
      } else {
        const res = await api.login({ email: targetEmail, password: targetPassword });
        setAuthToken(res.access_token);
        await storage.setToken(res.access_token);
        await storage.setUser(res.user);
      }
      router.replace('/');
    } catch (err: any) {
      setErrorMsg(err.message || 'Login failed. Please check your credentials.');
    } finally {
      setLoading(false);
    }
  };

  const handleFillDemo = () => {
    setEmail('operator@heliowise.com');
    setPassword('heliowise123');
    validateAndLogin('operator@heliowise.com', 'heliowise123');
  };

  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar style="dark" />

      <ScrollView
        contentContainerStyle={styles.scrollContent}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
      >
        {/* Brand Header Section */}
        <View style={styles.brandSection}>
          <View style={styles.iconWrapper}>
            <View style={styles.iconGlowRing} />
            <View style={styles.iconBox}>
              <MaterialIcons name="solar-power" size={32} color={colors.primaryContainer} />
            </View>
            <View style={styles.pulseDot} />
          </View>

          <Text style={styles.brandTitle}>HelioWise</Text>
          <Text style={styles.brandTagline}>Solar Energy Intelligence & Decision Support</Text>

          <View style={styles.platformBadge}>
            <View style={styles.platformBadgeDot} />
            <Text style={styles.platformBadgeText}>Verified Telemetry Gateway</Text>
          </View>
        </View>

        {/* Error Alert Banner */}
        {errorMsg && (
          <View style={styles.errorBanner}>
            <MaterialIcons name="error-outline" size={20} color="#DC2626" />
            <Text style={styles.errorText}>{errorMsg}</Text>
          </View>
        )}

        {/* Authentication Card Form */}
        <View style={styles.card}>
          {/* Email */}
          <View style={styles.fieldGroup}>
            <Text style={styles.fieldLabel}>Email Address</Text>
            <View style={styles.inputWrapper}>
              <MaterialIcons name="mail" size={20} color={colors.tertiary} style={styles.inputIcon} />
              <TextInput
                style={styles.textInput}
                value={email}
                onChangeText={(val) => {
                  setEmail(val);
                  if (errorMsg) setErrorMsg(null);
                }}
                placeholder="name@heliowise.com"
                placeholderTextColor={colors.outline}
                autoCapitalize="none"
                keyboardType="email-address"
                editable={!loading}
              />
            </View>
          </View>

          {/* Password */}
          <View style={styles.fieldGroup}>
            <View style={styles.passwordHeader}>
              <Text style={styles.fieldLabel}>Password</Text>
              <View style={styles.encryptedTag}>
                <MaterialIcons name="verified-user" size={13} color={colors.outline} />
                <Text style={styles.encryptedText}>Encrypted session</Text>
              </View>
            </View>
            <View style={styles.inputWrapper}>
              <MaterialIcons name="lock" size={20} color={colors.tertiary} style={styles.inputIcon} />
              <TextInput
                style={[styles.textInput, { paddingRight: 40 }]}
                value={password}
                onChangeText={(val) => {
                  setPassword(val);
                  if (errorMsg) setErrorMsg(null);
                }}
                placeholder="Enter your password"
                placeholderTextColor={colors.outline}
                secureTextEntry={!showPassword}
                editable={!loading}
              />
              <TouchableOpacity
                style={styles.eyeBtn}
                onPress={() => setShowPassword(!showPassword)}
                activeOpacity={0.7}
              >
                <MaterialIcons
                  name={showPassword ? 'visibility-off' : 'visibility'}
                  size={20}
                  color={colors.tertiary}
                />
              </TouchableOpacity>
            </View>
          </View>

          {/* Submit Button */}
          <TouchableOpacity
            style={[styles.submitBtn, loading && { opacity: 0.7 }]}
            onPress={() => validateAndLogin()}
            disabled={loading}
            activeOpacity={0.85}
          >
            {loading ? (
              <ActivityIndicator color="#FFFFFF" />
            ) : (
              <>
                <Text style={styles.submitBtnText}>Sign In to HelioWise</Text>
                <MaterialIcons name="arrow-forward" size={18} color="#FFFFFF" />
              </>
            )}
          </TouchableOpacity>

          {/* Demo Login Shortcut */}
          <TouchableOpacity
            style={styles.demoLoginBtn}
            onPress={handleFillDemo}
            disabled={loading}
            activeOpacity={0.7}
          >
            <MaterialIcons name="flash-on" size={16} color="#006946" />
            <Text style={styles.demoLoginText}>Quick Sign In as Demo Operator</Text>
          </TouchableOpacity>
        </View>

        {/* Footer Area */}
        <View style={styles.footer}>
          <View style={styles.signUpRow}>
            <Text style={styles.footerMutedText}>Don't have an account?</Text>
            <TouchableOpacity onPress={() => router.push('/signup')} activeOpacity={0.7}>
              <Text style={styles.signUpLink}>Create an account</Text>
            </TouchableOpacity>
          </View>

          <View style={styles.securityRow}>
            <MaterialIcons name="shield" size={14} color={colors.outline} />
            <Text style={styles.securityText}>
              Encrypted rooftop telemetry • Role-Based Access Control
            </Text>
          </View>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: colors.surfaceContainerLowest,
  },
  scrollContent: {
    paddingHorizontal: spacing.xl,
    paddingVertical: spacing.xl,
    justifyContent: 'center',
    minHeight: '100%',
  },
  brandSection: {
    alignItems: 'center',
    marginBottom: spacing.lg,
  },
  iconWrapper: {
    width: 60,
    height: 60,
    alignItems: 'center',
    justifyContent: 'center',
    position: 'relative',
    marginBottom: spacing.sm,
  },
  iconGlowRing: {
    position: 'absolute',
    width: 72,
    height: 72,
    borderRadius: 36,
    backgroundColor: colors.secondaryContainer,
    opacity: 0.4,
  },
  iconBox: {
    width: 54,
    height: 54,
    borderRadius: radii.xl,
    backgroundColor: colors.surfaceContainer,
    borderWidth: 1,
    borderColor: colors.border,
    alignItems: 'center',
    justifyContent: 'center',
  },
  pulseDot: {
    position: 'absolute',
    top: 0,
    right: 0,
    width: 10,
    height: 10,
    borderRadius: 5,
    backgroundColor: colors.primary,
    borderWidth: 2,
    borderColor: colors.surfaceContainerLowest,
  },
  brandTitle: {
    fontSize: typography.headlineLG.fontSize,
    fontWeight: '800',
    color: colors.primary,
    letterSpacing: -0.5,
  },
  brandTagline: {
    fontSize: typography.bodySM.fontSize,
    color: colors.tertiary,
    marginTop: 2,
    textAlign: 'center',
  },
  platformBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: colors.surfaceContainer,
    borderWidth: 1,
    borderColor: colors.border,
    paddingHorizontal: 12,
    paddingVertical: 5,
    borderRadius: radii.full,
    marginTop: spacing.md,
  },
  platformBadgeDot: {
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: colors.primaryContainer,
  },
  platformBadgeText: {
    fontSize: 10,
    fontWeight: '700',
    color: colors.primary,
    textTransform: 'uppercase',
    letterSpacing: 0.5,
  },
  errorBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: '#FEE2E2',
    borderColor: '#FCA5A5',
    borderWidth: 1,
    padding: 12,
    borderRadius: radii.lg,
    marginBottom: spacing.md,
  },
  errorText: {
    color: '#B91C1C',
    fontSize: 12,
    fontWeight: '600',
    flex: 1,
  },
  card: {
    backgroundColor: colors.surfaceContainerLow,
    borderRadius: radii.xl,
    padding: spacing.lg,
    borderWidth: 1,
    borderColor: colors.border,
    gap: spacing.md,
  },
  fieldGroup: {
    gap: 4,
  },
  fieldLabel: {
    fontSize: typography.labelMD.fontSize,
    fontWeight: '600',
    color: colors.onSurface,
  },
  inputWrapper: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.surfaceContainerLowest,
    borderRadius: radii.lg,
    borderWidth: 1,
    borderColor: colors.outlineVariant,
    paddingHorizontal: 12,
    height: 48,
  },
  inputIcon: {
    marginRight: spacing.sm,
  },
  textInput: {
    flex: 1,
    fontSize: typography.bodyMD.fontSize,
    color: colors.onSurface,
  },
  passwordHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  encryptedTag: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 3,
  },
  encryptedText: {
    fontSize: 10,
    color: colors.outline,
  },
  eyeBtn: {
    padding: 4,
  },
  submitBtn: {
    backgroundColor: colors.primaryContainer,
    height: 48,
    borderRadius: radii.lg,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    marginTop: spacing.xs,
  },
  submitBtnText: {
    fontSize: typography.labelMD.fontSize,
    fontWeight: '700',
    color: '#FFFFFF',
  },
  demoLoginBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    paddingVertical: 10,
    backgroundColor: '#E8F5E9',
    borderRadius: radii.lg,
    borderWidth: 1,
    borderColor: '#C8E6C9',
  },
  demoLoginText: {
    fontSize: 12,
    fontWeight: '700',
    color: '#006946',
  },
  footer: {
    alignItems: 'center',
    gap: spacing.md,
    marginTop: spacing.xl,
  },
  signUpRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  footerMutedText: {
    fontSize: typography.bodyMD.fontSize,
    color: colors.tertiary,
  },
  signUpLink: {
    fontSize: typography.labelMD.fontSize,
    fontWeight: '700',
    color: colors.primaryContainer,
  },
  securityRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    borderTopWidth: 1,
    borderTopColor: colors.border,
    paddingTop: spacing.sm,
    width: '100%',
    justifyContent: 'center',
  },
  securityText: {
    fontSize: typography.labelSM.fontSize,
    color: colors.outline,
  },
});

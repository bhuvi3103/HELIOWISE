// src/theme.ts - SolarSaathi Design Tokens (from Stitch MCP Design System)

export const colors = {
  // Brand
  primary: '#006946',
  primaryContainer: '#16845B',
  primaryHover: '#106344',
  onPrimaryContainer: '#F2FFF4',
  onPrimary: '#FFFFFF',

  // Secondary
  secondary: '#226A4B',
  secondaryContainer: '#A9F2CA',
  onSecondaryContainer: '#297151',
  secondaryAccent: '#E5F5ED',

  // Tertiary
  tertiary: '#505E58',
  tertiaryContainer: '#687771',

  // Surface & Background
  surface: '#FFFFFF',
  background: '#F7F9F8',
  surfaceBright: '#F0FCF6',
  surfaceContainerLow: '#EAF7F0',
  surfaceContainerLowest: '#FFFFFF',
  surfaceContainer: '#E4F1EA',
  surfaceContainerHighest: '#D9E5DF',

  // Neutral & Text
  onSurface: '#131E1A',
  onSurfaceVariant: '#3E4942',
  outline: '#6E7A72',
  outlineVariant: '#BDCAC0',
  border: '#E6EAE8',

  // Semantic & Alerts
  warning: '#D97706',
  warningBg: '#FEF3C7',
  warningBorder: '#FDE68A',
  error: '#BA1A1A',
  errorBg: '#FFDAD6',
  success: '#78D9AA',
  liveGreen: '#16845B',
};

export const spacing = {
  xs: 4,
  sm: 8,
  md: 16,
  lg: 20,
  xl: 24,
  xxl: 32,
};

export const typography = {
  headlineXL: { fontSize: 32, lineHeight: 38, fontWeight: '700' as const },
  headlineLG: { fontSize: 24, lineHeight: 30, fontWeight: '700' as const },
  headlineMD: { fontSize: 20, lineHeight: 26, fontWeight: '600' as const },
  metricDisplay: { fontSize: 36, lineHeight: 40, fontWeight: '800' as const },
  metricLarge: { fontSize: 28, lineHeight: 32, fontWeight: '700' as const },
  bodyLG: { fontSize: 16, lineHeight: 24, fontWeight: '400' as const },
  bodyMD: { fontSize: 14, lineHeight: 20, fontWeight: '400' as const },
  bodySM: { fontSize: 12, lineHeight: 16, fontWeight: '400' as const },
  labelMD: { fontSize: 13, lineHeight: 18, fontWeight: '600' as const },
  labelSM: { fontSize: 11, lineHeight: 14, fontWeight: '600' as const },
};

export const radii = {
  sm: 4,
  md: 8,
  lg: 12,
  xl: 16,
  full: 9999,
};

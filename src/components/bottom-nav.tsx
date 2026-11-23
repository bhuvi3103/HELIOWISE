import React from 'react';
import { View, Text, TouchableOpacity, StyleSheet, Platform } from 'react-native';
import { useRouter, usePathname } from 'expo-router';
import { MaterialIcons } from '@expo/vector-icons';
import { colors, radii, spacing, typography } from '@/theme';

export function BottomNav() {
  const router = useRouter();
  const pathname = usePathname();

  const tabs = [
    { name: 'Home', route: '/', icon: 'home' as const },
    { name: 'Forecast', route: '/forecast', icon: 'query-stats' as const },
    { name: 'History', route: '/history', icon: 'history' as const },
    { name: 'Alerts', route: '/alerts', icon: 'notifications-active' as const, badge: true },
    { name: 'Profile', route: '/profile', icon: 'person' as const },
  ];

  return (
    <View style={styles.container}>
      <View style={styles.navBar}>
        {tabs.map((tab) => {
          const isActive = pathname === tab.route || (tab.route === '/' && pathname === '');
          return (
            <TouchableOpacity
              key={tab.name}
              onPress={() => router.push(tab.route as any)}
              activeOpacity={0.7}
              style={[
                styles.tabItem,
                isActive && styles.activeTabPill,
              ]}>
              <View style={styles.iconWrapper}>
                <MaterialIcons
                  name={tab.icon}
                  size={20}
                  color={isActive ? colors.onSecondaryContainer : colors.onSurfaceVariant}
                />
                {tab.badge && !isActive && (
                  <View style={styles.badgeDot} />
                )}
              </View>
              <Text
                style={[
                  styles.tabLabel,
                  {
                    color: isActive ? colors.onSecondaryContainer : colors.onSurfaceVariant,
                    fontWeight: isActive ? '700' : '500',
                  },
                ]}>
                {tab.name}
              </Text>
            </TouchableOpacity>
          );
        })}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    position: 'absolute',
    bottom: 0,
    left: 0,
    right: 0,
    backgroundColor: colors.surfaceContainerLowest,
    borderTopWidth: 1,
    borderTopColor: colors.border,
    paddingBottom: Platform.OS === 'ios' ? 24 : 8,
    paddingTop: 8,
    zIndex: 100,
    elevation: 8,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: -2 },
    shadowOpacity: 0.05,
    shadowRadius: 6,
  },
  navBar: {
    flexDirection: 'row',
    justifyContent: 'space-around',
    alignItems: 'center',
    paddingHorizontal: spacing.sm,
  },
  tabItem: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 4,
    paddingHorizontal: 12,
    borderRadius: radii.full,
  },
  activeTabPill: {
    backgroundColor: colors.secondaryContainer,
  },
  iconWrapper: {
    position: 'relative',
    alignItems: 'center',
    justifyContent: 'center',
  },
  tabLabel: {
    fontSize: typography.labelSM.fontSize,
    marginTop: 2,
  },
  badgeDot: {
    position: 'absolute',
    top: -1,
    right: -3,
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: colors.warning,
    borderWidth: 1,
    borderColor: colors.surfaceContainerLowest,
  },
});

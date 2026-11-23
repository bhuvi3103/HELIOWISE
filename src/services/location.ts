/**
 * HelioWise Location-Aware Service
 * Manages device GPS detection, reverse geocoding, permission lifecycle,
 * and regional solar site manual selection.
 */

import * as Location from 'expo-location';

export interface LocationInfo {
  latitude: number;
  longitude: number;
  cityName: string;
  regionName: string;
  countryName: string;
  isGpsDetected: boolean;
  permissionGranted: boolean;
}

export const PRESET_SOLAR_HUBS: LocationInfo[] = [
  {
    latitude: 11.9348,
    longitude: 79.8332,
    cityName: 'Puducherry',
    regionName: 'Puducherry',
    countryName: 'India',
    isGpsDetected: false,
    permissionGranted: true,
  },
  {
    latitude: 13.0827,
    longitude: 80.2707,
    cityName: 'Chennai',
    regionName: 'Tamil Nadu',
    countryName: 'India',
    isGpsDetected: false,
    permissionGranted: true,
  },
  {
    latitude: 12.9716,
    longitude: 77.5946,
    cityName: 'Bengaluru',
    regionName: 'Karnataka',
    countryName: 'India',
    isGpsDetected: false,
    permissionGranted: true,
  },
  {
    latitude: 17.3850,
    longitude: 78.4867,
    cityName: 'Hyderabad',
    regionName: 'Telangana',
    countryName: 'India',
    isGpsDetected: false,
    permissionGranted: true,
  },
];

export async function detectDeviceLocation(): Promise<LocationInfo> {
  try {
    const { status } = await Location.requestForegroundPermissionsAsync();

    if (status !== 'granted') {
      console.log('[Location] Permission not granted, falling back to default verified pilot hub.');
      return {
        ...PRESET_SOLAR_HUBS[0],
        permissionGranted: false,
      };
    }

    // High accuracy current position
    const loc = await Location.getCurrentPositionAsync({
      accuracy: Location.Accuracy.Balanced,
    });

    const lat = loc.coords.latitude;
    const lon = loc.coords.longitude;

    // Reverse geocode to extract human-readable locality
    let city = 'Detected Site';
    let region = '';
    let country = 'India';

    try {
      const geocoded = await Location.reverseGeocodeAsync({ latitude: lat, longitude: lon });
      if (geocoded.length > 0) {
        const item = geocoded[0];
        city = item.city || item.subregion || item.district || 'Local Site';
        region = item.region || item.country || '';
        country = item.country || 'India';
      }
    } catch (geoErr) {
      console.warn('[Location] Reverse geocoding failed:', geoErr);
    }

    return {
      latitude: Number(lat.toFixed(4)),
      longitude: Number(lon.toFixed(4)),
      cityName: city,
      regionName: region,
      countryName: country,
      isGpsDetected: true,
      permissionGranted: true,
    };
  } catch (error) {
    console.warn('[Location] GPS detection error:', error);
    return {
      ...PRESET_SOLAR_HUBS[0],
      permissionGranted: false,
    };
  }
}

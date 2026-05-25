"""
Service layer for vessel tracking
Handles AIS integration and business logic
"""

from django.utils import timezone
from django.db.models import Q, Avg, Count
from decimal import Decimal
import logging
import os
import requests
from django.conf import settings

from .models import Vessel, VesselPosition, VesselNote, VesselRoute

logger = logging.getLogger(__name__)


class VesselService:
    """
    Service class for vessel-related business logic
    """
    
    @staticmethod
    def search_vessels(filters):
        """
        Search vessels with multiple filters
        """
        queryset = Vessel.objects.filter(is_deleted=False)
        
        # Text search (name, MMSI, IMO)
        if filters.get('query'):
            query = filters['query']
            queryset = queryset.filter(
                Q(vessel_name__icontains=query) |
                Q(mmsi__icontains=query) |
                Q(imo_number__icontains=query)
            )
        
        # Vessel type filter
        if filters.get('vessel_type'):
            queryset = queryset.filter(vessel_type=filters['vessel_type'])
        
        # Status filter
        if filters.get('status'):
            queryset = queryset.filter(status=filters['status'])
        
        # Flag country filter
        if filters.get('flag_country'):
            queryset = queryset.filter(flag_country=filters['flag_country'])
        
        # Tracked status filter
        if filters.get('is_tracked') is not None:
            queryset = queryset.filter(is_tracked=filters['is_tracked'])
        
        # Speed range filter
        if filters.get('min_speed') is not None:
            queryset = queryset.filter(speed_over_ground__gte=filters['min_speed'])
        if filters.get('max_speed') is not None:
            queryset = queryset.filter(speed_over_ground__lte=filters['max_speed'])
        
        # Bounding box filter (for map view)
        if all(k in filters for k in ['min_lat', 'max_lat', 'min_lon', 'max_lon']):
            queryset = queryset.filter(
                latitude__gte=filters['min_lat'],
                latitude__lte=filters['max_lat'],
                longitude__gte=filters['min_lon'],
                longitude__lte=filters['max_lon']
            )
        
        return queryset
    
    @staticmethod
    def get_vessel_track(vessel_id, start_time=None, end_time=None):
        """
        Get historical track for a vessel
        """
        try:
            vessel = Vessel.objects.get(id=vessel_id, is_deleted=False)
        except Vessel.DoesNotExist:
            return None
        
        positions = VesselPosition.objects.filter(vessel=vessel)
        
        if start_time:
            positions = positions.filter(timestamp__gte=start_time)
        if end_time:
            positions = positions.filter(timestamp__lte=end_time)
        
        positions = positions.order_by('timestamp')
        
        # Calculate statistics
        track_data = {
            'vessel_id': vessel.id,
            'vessel_name': vessel.vessel_name,
            'mmsi': vessel.mmsi,
            'positions': positions,
            'start_time': positions.first().timestamp if positions.exists() else None,
            'end_time': positions.last().timestamp if positions.exists() else None,
        }
        
        # Calculate average speed
        avg_speed = positions.aggregate(Avg('speed_over_ground'))['speed_over_ground__avg']
        if avg_speed:
            track_data['average_speed'] = round(Decimal(str(avg_speed)), 2)
        
        return track_data
    
    @staticmethod
    def update_vessel_position(vessel, position_data):
        """
        Update vessel's current position and create historical record
        """
        # Update vessel's current position
        vessel.latitude = position_data['latitude']
        vessel.longitude = position_data['longitude']
        vessel.speed_over_ground = position_data.get('speed_over_ground')
        vessel.course_over_ground = position_data.get('course_over_ground')
        vessel.heading = position_data.get('heading')
        vessel.last_position_update = timezone.now()
        vessel.save(update_fields=[
            'latitude', 'longitude', 'speed_over_ground',
            'course_over_ground', 'heading', 'last_position_update'
        ])
        
        # Create historical position record
        position = VesselPosition.objects.create(
            vessel=vessel,
            latitude=position_data['latitude'],
            longitude=position_data['longitude'],
            speed_over_ground=position_data.get('speed_over_ground'),
            course_over_ground=position_data.get('course_over_ground'),
            heading=position_data.get('heading'),
            navigational_status=position_data.get('navigational_status'),
            timestamp=position_data.get('timestamp', timezone.now()),
            data_source=position_data.get('data_source', 'api')
        )
        
        logger.info(f"Updated position for vessel {vessel.vessel_name} (MMSI: {vessel.mmsi})")
        return position
    
    @staticmethod
    def bulk_update_positions(position_data_list):
        """
        Bulk update vessel positions from AIS data
        """
        updated_count = 0
        errors = []
        
        for data in position_data_list:
            try:
                vessel = Vessel.objects.get(mmsi=data['mmsi'])
                VesselService.update_vessel_position(vessel, data)
                updated_count += 1
            except Vessel.DoesNotExist:
                errors.append(f"Vessel with MMSI {data['mmsi']} not found")
            except Exception as e:
                errors.append(f"Error updating {data.get('mmsi')}: {str(e)}")
                logger.error(f"Error in bulk update: {str(e)}")
        
        logger.info(f"Bulk position update: {updated_count} successful, {len(errors)} errors")
        return {'updated': updated_count, 'errors': errors}
    
    @staticmethod
    def get_vessels_in_area(min_lat, max_lat, min_lon, max_lon):
        """
        Get all vessels in a geographic bounding box
        """
        return Vessel.objects.filter(
            is_deleted=False,
            latitude__gte=min_lat,
            latitude__lte=max_lat,
            longitude__gte=min_lon,
            longitude__lte=max_lon
        )
    
    @staticmethod
    def calculate_distance(lat1, lon1, lat2, lon2):
        """
        Calculate distance between two coordinates using Haversine formula
        Returns distance in nautical miles
        """
        from math import radians, sin, cos, sqrt, atan2
        
        R = 3440.065  # Earth's radius in nautical miles
        
        lat1_rad = radians(float(lat1))
        lat2_rad = radians(float(lat2))
        lon1_rad = radians(float(lon1))
        lon2_rad = radians(float(lon2))
        
        dlat = lat2_rad - lat1_rad
        dlon = lon2_rad - lon1_rad
        
        a = sin(dlat/2)**2 + cos(lat1_rad) * cos(lat2_rad) * sin(dlon/2)**2
        c = 2 * atan2(sqrt(a), sqrt(1-a))
        
        distance = R * c
        return round(distance, 2)


class AISIntegrationService:
    """
    Service for integrating with external AIS data providers
    Supports multiple free AIS data sources:
    - AISHub (Free, no API key required) - Primary source for vessel positions
    - AIS Stream (Free tier available)
    - MarineTraffic API (Fallback)
    - StormGlass API (For weather data, not vessel tracking)
    """
    
    def __init__(self):
        self.api_key = settings.MARINETRAFFIC_API_KEY
        self.marinesia_api_key = getattr(settings, 'MARINESIA_API_KEY', '') or os.getenv('MARINESIA_API_KEY', '')
        self.stormglass_api_key = getattr(settings, 'STORMGLASS_API_KEY', '')
        self.base_url = 'https://services.marinetraffic.com/api'
        self.marinesia_url = 'https://api.marinesia.com/api/v1'
        self.aishub_url = 'http://data.aishub.net/ws.php'
        self.aisstream_url = 'https://stream.aisstream.io/v0'
        self.stormglass_url = 'https://api.stormglass.io/v2'
    
    def fetch_vessel_position(self, mmsi):
        """
        Fetch current position for a vessel by MMSI
        Tries AISHub (free) first, then falls back to other sources
        """
        # Try AISHub first (FREE - No API key required)
        position = self._fetch_from_aishub(mmsi)
        if position:
            return position
        
        # Try MarineTraffic if API key is configured
        if self.api_key:
            position = self._fetch_from_marinetraffic(mmsi)
            if position:
                return position
        
        # Return mock data for development
        logger.warning(f"Using mock data for MMSI {mmsi}")
        return self._mock_vessel_position(mmsi)
    
    def _fetch_from_aishub(self, mmsi):
        """
        Fetch vessel data from AISHub (FREE service)
        API Docs: http://www.aishub.net/api
        """
        try:
            params = {
                'username': 'AH_DEMO',  # Free demo access
                'format': 1,  # JSON format
                'output': 'json',
                'compress': 0,
                'mmsi': mmsi
            }
            
            response = requests.get(self.aishub_url, params=params, timeout=10)
            response.raise_for_status()
            
            data = response.json()
            
            if data and data.get('ERROR') == 'False' and len(data.get('data', [])) > 0:
                vessel_data = data['data'][0]
                return {
                    'mmsi': vessel_data.get('MMSI'),
                    'latitude': float(vessel_data.get('LATITUDE', 0)),
                    'longitude': float(vessel_data.get('LONGITUDE', 0)),
                    'speed_over_ground': float(vessel_data.get('SOG', 0)),
                    'course_over_ground': float(vessel_data.get('COG', 0)),
                    'heading': int(vessel_data.get('HEADING', 0)),
                    'navigational_status': vessel_data.get('NAVSTAT', 'unknown'),
                    'timestamp': timezone.now(),
                    'data_source': 'aishub',
                    'vessel_name': vessel_data.get('NAME', ''),
                    'vessel_type': vessel_data.get('TYPE', ''),
                    'destination': vessel_data.get('DESTINATION', ''),
                    'eta': vessel_data.get('ETA', '')
                }
            
            return None
            
        except Exception as e:
            logger.error(f"Error fetching from AISHub for MMSI {mmsi}: {str(e)}")
            return None
    
    def _fetch_from_marinetraffic(self, mmsi):
        """
        Fetch vessel data from MarineTraffic API (requires paid API key)
        """
        try:
            url = f"{self.base_url}/exportvessel/v:8/{self.api_key}/timespan:10/mmsi:{mmsi}/protocol:json"
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            
            data = response.json()
            if data and len(data) > 0:
                vessel_data = data[0]
                return {
                    'mmsi': vessel_data.get('MMSI'),
                    'latitude': vessel_data.get('LAT'),
                    'longitude': vessel_data.get('LON'),
                    'speed_over_ground': vessel_data.get('SPEED'),
                    'course_over_ground': vessel_data.get('COURSE'),
                    'heading': vessel_data.get('HEADING'),
                    'navigational_status': vessel_data.get('STATUS'),
                    'timestamp': timezone.now(),
                    'data_source': 'marinetraffic'
                }
            
            return None
            
        except Exception as e:
            logger.error(f"Error fetching from MarineTraffic for MMSI {mmsi}: {str(e)}")
            return None
    
    def fetch_vessels_in_area(self, min_lat, max_lat, min_lon, max_lon):
        """
        Fetch all vessels in a geographic area
        Prioritizes MarineSia API (if key configured), then AISHub, then MarineTraffic
        StormGlass API is used for weather data enhancement (not vessel positions)
        """
        vessels = []
        
        # PRIORITY 1: Try MarineSia API first (if API key is configured) - Best quality data
        if self.marinesia_api_key:
            marinesia_vessels = self._fetch_area_from_marinesia(min_lat, max_lat, min_lon, max_lon)
            if marinesia_vessels:
                logger.info(f"Fetched {len(marinesia_vessels)} vessels from MarineSia")
                vessels.extend(marinesia_vessels)
        
        # PRIORITY 2: Try AISHub (FREE) - Fallback for real-time vessel positions
        aishub_vessels = self._fetch_area_from_aishub(min_lat, max_lat, min_lon, max_lon)
        if aishub_vessels:
            logger.info(f"Fetched {len(aishub_vessels)} vessels from AISHub")
            # Merge with existing vessels (avoid duplicates by MMSI)
            existing_mmsis = {v.get('mmsi') for v in vessels}
            for av in aishub_vessels:
                if av.get('mmsi') and av.get('mmsi') not in existing_mmsis:
                    vessels.append(av)
        
        # PRIORITY 3: Try MarineTraffic if API key is configured
        if self.api_key:
            mt_vessels = self._fetch_area_from_marinetraffic(min_lat, max_lat, min_lon, max_lon)
            if mt_vessels:
                existing_mmsis = {v.get('mmsi') for v in vessels}
                for mtv in mt_vessels:
                    if mtv.get('mmsi') and mtv.get('mmsi') not in existing_mmsis:
                        vessels.append(mtv)
        
        # Enhance with weather data from StormGlass if API key is available
        if vessels and self.stormglass_api_key:
            try:
                vessels = self._enhance_vessels_with_weather(vessels, min_lat, max_lat, min_lon, max_lon)
            except Exception as e:
                logger.warning(f"Failed to enhance with StormGlass weather data: {str(e)}")
        
        # If no vessels found and in development, return sample data for testing
        if len(vessels) == 0:
            # Check if we're in development mode
            from django.conf import settings
            if settings.DEBUG:
                logger.info("No vessels from APIs, returning sample data for testing")
                vessels = self._get_sample_vessels_for_area(min_lat, max_lat, min_lon, max_lon)
        
        logger.info(f"Total {len(vessels)} vessels fetched from AIS sources")
        return vessels
    
    def _get_sample_vessels_for_area(self, min_lat, max_lat, min_lon, max_lon):
        """
        Generate sample vessels within the bounding box for testing
        Only used when APIs fail and DEBUG=True
        """
        import random
        
        # Calculate center of bounding box
        center_lat = (min_lat + max_lat) / 2
        center_lon = (min_lon + max_lon) / 2
        
        # Generate 5-10 sample vessels around the center
        num_vessels = random.randint(5, 10)
        sample_vessels = []
        
        vessel_types = ['Cargo', 'Tanker', 'Container', 'Passenger', 'Fishing', 'Tug']
        statuses = ['underway', 'at_anchor', 'moored', 'fishing']
        
        for i in range(num_vessels):
            # Random position within bounding box
            lat = random.uniform(min_lat, max_lat)
            lon = random.uniform(min_lon, max_lon)
            
            # Ensure valid coordinates
            lat = max(-90, min(90, lat))
            lon = max(-180, min(180, lon))
            
            sample_vessels.append({
                'mmsi': f'2{random.randint(10000000, 99999999)}',
                'name': f'Sample Vessel {i+1}',
                'latitude': round(lat, 6),
                'longitude': round(lon, 6),
                'speed': round(random.uniform(0, 20), 1),
                'course': round(random.uniform(0, 360), 1),
                'heading': random.randint(0, 359),
                'status': random.choice(statuses),
                'vessel_type': random.choice(vessel_types),
                'destination': f'Port {random.randint(1, 10)}',
                'eta': '',
                'timestamp': timezone.now().isoformat(),
                'source': 'sample_data'
            })
        
        return sample_vessels
    
    def _enhance_vessels_with_weather(self, vessels, min_lat, max_lat, min_lon, max_lon):
        """
        Enhance vessel data with weather information from StormGlass API
        Note: StormGlass provides weather data, not vessel positions
        """
        try:
            # Get weather data for the center of the area
            center_lat = (min_lat + max_lat) / 2
            center_lon = (min_lon + max_lon) / 2
            
            weather = self._fetch_weather_from_stormglass(center_lat, center_lon)
            
            if weather:
                # Add weather info to each vessel
                for vessel in vessels:
                    vessel['weather'] = weather
                    vessel['weather_source'] = 'stormglass'
                logger.info("Enhanced vessels with StormGlass weather data")
            
            return vessels
        except Exception as e:
            logger.warning(f"Error enhancing vessels with weather: {str(e)}")
            return vessels
    
    def _fetch_weather_from_stormglass(self, lat, lon):
        """
        Fetch marine weather data from StormGlass API
        API Documentation: https://docs.stormglass.io/
        """
        if not self.stormglass_api_key:
            return None
        
        try:
            url = f"{self.stormglass_url}/weather/point"
            params = {
                'lat': lat,
                'lng': lon,
                'params': 'waveHeight,waveDirection,windSpeed,windDirection,airTemperature,waterTemperature',
                'source': 'noaa'
            }
            headers = {
                'Authorization': self.stormglass_api_key
            }
            
            response = requests.get(url, params=params, headers=headers, timeout=10)
            response.raise_for_status()
            
            data = response.json()
            if data and 'hours' in data and len(data['hours']) > 0:
                current = data['hours'][0]
                return {
                    'wave_height': current.get('waveHeight', {}).get('noaa', 0),
                    'wave_direction': current.get('waveDirection', {}).get('noaa', 0),
                    'wind_speed': current.get('windSpeed', {}).get('noaa', 0),
                    'wind_direction': current.get('windDirection', {}).get('noaa', 0),
                    'air_temperature': current.get('airTemperature', {}).get('noaa', 0),
                    'water_temperature': current.get('waterTemperature', {}).get('noaa', 0),
                }
            
            return None
        except Exception as e:
            logger.warning(f"Error fetching weather from StormGlass: {str(e)}")
            return None
    
    def _fetch_area_from_aishub(self, min_lat, max_lat, min_lon, max_lon):
        """
        Fetch vessels in an area from AISHub (FREE service)
        Enhanced to fetch more comprehensive real-time AIS data
        """
        try:
            params = {
                'username': 'AH_DEMO',  # Free demo access
                'format': 1,  # JSON format
                'output': 'json',
                'compress': 0,
                'latmin': min_lat,
                'latmax': max_lat,
                'lonmin': min_lon,
                'lonmax': max_lon
            }
            
            response = requests.get(self.aishub_url, params=params, timeout=30)
            response.raise_for_status()
            
            data = response.json()
            
            # Handle AISHub response - check for errors
            if isinstance(data, list) and len(data) > 0 and data[0].get('ERROR'):
                error_msg = data[0].get('ERROR_MESSAGE', 'Unknown error')
                logger.warning(f"AISHub error: {error_msg}")
                # Try without authentication for public data
                return []
            
            if data and (data.get('ERROR') == 'False' or data.get('ERROR') == False):
                vessels_data = data.get('data', [])
                formatted_vessels = []
                
                for vessel in vessels_data:
                    try:
                        lat = float(vessel.get('LATITUDE', 0))
                        lon = float(vessel.get('LONGITUDE', 0))
                        
                        # Validate coordinates
                        if lat == 0 and lon == 0:
                            continue
                        if not (-90 <= lat <= 90) or not (-180 <= lon <= 180):
                            continue
                        
                        formatted_vessels.append({
                            'mmsi': str(vessel.get('MMSI', '')),
                            'name': vessel.get('NAME', 'Unknown').strip() or f"Vessel {vessel.get('MMSI', '')}",
                            'latitude': lat,
                            'longitude': lon,
                            'speed': float(vessel.get('SOG', 0)),
                            'course': float(vessel.get('COG', 0)),
                            'heading': int(vessel.get('HEADING', 0)) if vessel.get('HEADING') else None,
                            'status': self._map_nav_status(vessel.get('NAVSTAT', '')),
                            'vessel_type': self._map_vessel_type(vessel.get('TYPE', '')),
                            'destination': vessel.get('DESTINATION', '').strip() or None,
                            'eta': vessel.get('ETA', ''),
                            'timestamp': vessel.get('TIME'),
                            'source': 'aishub'
                        })
                    except (ValueError, TypeError) as e:
                        logger.warning(f"Error parsing vessel data: {str(e)}")
                        continue
                
                logger.info(f"Fetched {len(formatted_vessels)} vessels from AISHub")
                return formatted_vessels
            
            return []
            
        except Exception as e:
            logger.error(f"Error fetching area from AISHub: {str(e)}")
            return []
    
    def _map_nav_status(self, navstat_code):
        """Map AIS navigational status code to readable status"""
        status_map = {
            '0': 'underway',
            '1': 'at_anchor',
            '2': 'not_under_command',
            '3': 'restricted_maneuverability',
            '4': 'restricted_maneuverability',
            '5': 'moored',
            '6': 'aground',
            '7': 'fishing',
            '8': 'under_sail',
        }
        return status_map.get(str(navstat_code), 'underway')
    
    def _map_vessel_type(self, type_code):
        """Map AIS vessel type code to readable type"""
        # Simplified mapping - AIS type codes are more complex
        type_map = {
            '30': 'fishing',
            '31': 'fishing',
            '32': 'fishing',
            '50': 'military',
            '51': 'military',
            '52': 'military',
            '60': 'passenger',
            '61': 'passenger',
            '70': 'cargo',
            '71': 'cargo',
            '80': 'tanker',
            '81': 'tanker',
        }
        return type_map.get(str(type_code), 'cargo')
    
    def _fetch_area_from_marinesia(self, min_lat, max_lat, min_lon, max_lon):
        """
        Fetch vessels in an area from MarineSia API
        API Documentation: https://api.marinesia.com/docs
        Note: MarineSia API may require different authentication or endpoint format
        """
        try:
            # Try different MarineSia API endpoint formats
            # Format 1: Standard search endpoint
            url = f"{self.marinesia_url}/vessels/search"
            headers = {
                'Authorization': f'Bearer {self.marinesia_api_key}',
                'X-API-Key': self.marinesia_api_key
            }
            params = {
                'min_lat': min_lat,
                'max_lat': max_lat,
                'min_lon': min_lon,
                'max_lon': max_lon,
                'limit': 1000
            }
            
            # Try with Authorization header first
            response = requests.get(url, params=params, headers=headers, timeout=30)
            
            # If 401, try with key in params instead
            if response.status_code == 401:
                params['key'] = self.marinesia_api_key
                params['api_key'] = self.marinesia_api_key
                headers = {}
                response = requests.get(url, params=params, headers=headers, timeout=30)
            
            # If still failing, try alternative endpoint
            if response.status_code == 401 or response.status_code == 404:
                # Try alternative endpoint format
                url = f"{self.marinesia_url}/vessels"
                params = {
                    'key': self.marinesia_api_key,
                    'lat_min': min_lat,
                    'lat_max': max_lat,
                    'lon_min': min_lon,
                    'lon_max': max_lon
                }
                response = requests.get(url, params=params, timeout=30)
            
            response.raise_for_status()
            
            data = response.json()
            
            # Handle different response formats
            if isinstance(data, list):
                vessels_list = data
            elif isinstance(data, dict) and 'vessels' in data:
                vessels_list = data['vessels']
            elif isinstance(data, dict) and 'data' in data:
                vessels_list = data['data']
            elif isinstance(data, dict) and 'results' in data:
                vessels_list = data['results']
            else:
                logger.warning(f"Unexpected MarineSia response format: {type(data)}")
                return []
            
            formatted_vessels = []
            for vessel_data in vessels_list:
                try:
                    # Handle different field name variations
                    lat = float(vessel_data.get('latitude') or vessel_data.get('lat') or vessel_data.get('LATITUDE') or 0)
                    lon = float(vessel_data.get('longitude') or vessel_data.get('lon') or vessel_data.get('lng') or vessel_data.get('LONGITUDE') or 0)
                    
                    # Validate coordinates
                    if lat == 0 and lon == 0:
                        continue
                    if not (-90 <= lat <= 90) or not (-180 <= lon <= 180):
                        continue
                    if not (min_lat <= lat <= max_lat) or not (min_lon <= lon <= max_lon):
                        continue
                    
                    formatted_vessels.append({
                        'mmsi': str(vessel_data.get('mmsi') or vessel_data.get('MMSI') or ''),
                        'name': (vessel_data.get('name') or vessel_data.get('shipname') or vessel_data.get('SHIPNAME') or vessel_data.get('vessel_name') or 'Unknown').strip() or f"Vessel {vessel_data.get('mmsi', '')}",
                        'latitude': lat,
                        'longitude': lon,
                        'speed': float(vessel_data.get('speed') or vessel_data.get('SOG') or vessel_data.get('speed_over_ground') or 0),
                        'course': float(vessel_data.get('course') or vessel_data.get('COG') or vessel_data.get('course_over_ground') or 0),
                        'heading': int(vessel_data.get('heading') or vessel_data.get('HEADING') or 0) if vessel_data.get('heading') or vessel_data.get('HEADING') else None,
                        'status': vessel_data.get('status') or vessel_data.get('STATUS') or vessel_data.get('navigational_status') or 'underway',
                        'vessel_type': vessel_data.get('type') or vessel_data.get('TYPE') or vessel_data.get('vessel_type') or vessel_data.get('shiptype') or 'cargo',
                        'destination': (vessel_data.get('destination') or vessel_data.get('DESTINATION') or '').strip() or None,
                        'eta': vessel_data.get('eta') or vessel_data.get('ETA') or '',
                        'timestamp': vessel_data.get('timestamp') or vessel_data.get('TIME') or vessel_data.get('last_update'),
                        'source': 'marinesia'
                    })
                except (ValueError, TypeError) as e:
                    logger.debug(f"Error parsing MarineSia vessel data: {str(e)}")
                    continue
            
            if formatted_vessels:
                logger.info(f"Fetched {len(formatted_vessels)} vessels from MarineSia")
            return formatted_vessels
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Error fetching area from MarineSia: {str(e)}")
            return []
        except Exception as e:
            logger.error(f"Unexpected error fetching from MarineSia: {str(e)}")
            return []
    
    def _fetch_area_from_marinetraffic(self, min_lat, max_lat, min_lon, max_lon):
        """
        Fetch vessels in an area from MarineTraffic API
        """
        try:
            url = f"{self.base_url}/exportvessels/v:8/{self.api_key}/"
            url += f"minlat:{min_lat}/maxlat:{max_lat}/minlon:{min_lon}/maxlon:{max_lon}/"
            url += "protocol:json"
            
            response = requests.get(url, timeout=30)
            response.raise_for_status()
            
            return response.json()
            
        except Exception as e:
            logger.error(f"Error fetching area from MarineTraffic: {str(e)}")
            return []
    
    def _enhance_vessels_with_weather(self, vessels, min_lat, max_lat, min_lon, max_lon):
        """
        Enhance vessel data with weather information from StormGlass API
        Note: StormGlass provides weather data, not vessel positions
        """
        try:
            # Get weather data for the center of the area
            center_lat = (min_lat + max_lat) / 2
            center_lon = (min_lon + max_lon) / 2
            
            weather = self._fetch_weather_from_stormglass(center_lat, center_lon)
            
            if weather:
                # Add weather info to each vessel
                for vessel in vessels:
                    vessel['weather'] = weather
                    vessel['weather_source'] = 'stormglass'
                logger.info("Enhanced vessels with StormGlass weather data")
            
            return vessels
        except Exception as e:
            logger.warning(f"Error enhancing vessels with weather: {str(e)}")
            return vessels
    
    def _fetch_weather_from_stormglass(self, lat, lon):
        """
        Fetch marine weather data from StormGlass API
        API Documentation: https://docs.stormglass.io/
        """
        if not self.stormglass_api_key:
            return None
        
        try:
            url = f"{self.stormglass_url}/weather/point"
            params = {
                'lat': lat,
                'lng': lon,
                'params': 'waveHeight,waveDirection,windSpeed,windDirection,airTemperature,waterTemperature',
                'source': 'noaa'
            }
            headers = {
                'Authorization': self.stormglass_api_key
            }
            
            response = requests.get(url, params=params, headers=headers, timeout=10)
            response.raise_for_status()
            
            data = response.json()
            if data and 'hours' in data and len(data['hours']) > 0:
                current = data['hours'][0]
                return {
                    'wave_height': current.get('waveHeight', {}).get('noaa', 0),
                    'wave_direction': current.get('waveDirection', {}).get('noaa', 0),
                    'wind_speed': current.get('windSpeed', {}).get('noaa', 0),
                    'wind_direction': current.get('windDirection', {}).get('noaa', 0),
                    'air_temperature': current.get('airTemperature', {}).get('noaa', 0),
                    'water_temperature': current.get('waterTemperature', {}).get('noaa', 0),
                }
            
            return None
        except Exception as e:
            logger.warning(f"Error fetching weather from StormGlass: {str(e)}")
            return None
    
    def _mock_vessel_position(self, mmsi):
        """
        Return mock position data for development
        """
        import random
        
        return {
            'mmsi': mmsi,
            'latitude': round(random.uniform(-90, 90), 6),
            'longitude': round(random.uniform(-180, 180), 6),
            'speed_over_ground': round(random.uniform(0, 20), 1),
            'course_over_ground': round(random.uniform(0, 360), 1),
            'heading': random.randint(0, 359),
            'navigational_status': 'underway',
            'timestamp': timezone.now(),
            'data_source': 'mock'
        }


class VesselAnalyticsService:
    """
    Service for vessel analytics and statistics
    """
    
    @staticmethod
    def get_fleet_statistics():
        """
        Get overall fleet statistics
        """
        total_vessels = Vessel.objects.filter(is_deleted=False).count()
        tracked_vessels = Vessel.objects.filter(is_deleted=False, is_tracked=True).count()
        
        by_type = Vessel.objects.filter(is_deleted=False).values('vessel_type').annotate(
            count=Count('id')
        )
        
        by_status = Vessel.objects.filter(is_deleted=False).values('status').annotate(
            count=Count('id')
        )
        
        return {
            'total_vessels': total_vessels,
            'tracked_vessels': tracked_vessels,
            'by_type': list(by_type),
            'by_status': list(by_status),
        }
    
    @staticmethod
    def get_vessel_statistics(vessel_id, days=30):
        """
        Get statistics for a specific vessel
        """
        from datetime import timedelta
        
        vessel = Vessel.objects.get(id=vessel_id)
        cutoff_date = timezone.now() - timedelta(days=days)
        
        positions = VesselPosition.objects.filter(
            vessel=vessel,
            timestamp__gte=cutoff_date
        )
        
        stats = positions.aggregate(
            avg_speed=Avg('speed_over_ground'),
            position_count=Count('id')
        )
        
        return {
            'vessel_id': vessel.id,
            'vessel_name': vessel.vessel_name,
            'period_days': days,
            'average_speed': round(stats['avg_speed'], 2) if stats['avg_speed'] else 0,
            'position_updates': stats['position_count'],
        }

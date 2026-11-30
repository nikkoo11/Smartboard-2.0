"""Custom throttle classes for the ESP32 device API.

Each scope gets its own rate-limit bucket, so status polling never
consumes capture-request capacity, and vice versa. Identification is
IP-based for anonymous device endpoints (matching the single-device
deployment), and user-based for authenticated device endpoints.
"""
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class DeviceStatusThrottle(AnonRateThrottle):
    scope = 'device_status'


class DeviceProcessingThrottle(AnonRateThrottle):
    scope = 'device_processing'


class DeviceCaptureRequestThrottle(AnonRateThrottle):
    scope = 'device_capture_request'


class DeviceCaptureUploadThrottle(AnonRateThrottle):
    scope = 'device_capture_upload'


class DeviceEndSessionThrottle(AnonRateThrottle):
    scope = 'device_end_session'


class DeviceFinalizeThrottle(AnonRateThrottle):
    scope = 'device_finalize'


class DeviceRetryThrottle(AnonRateThrottle):
    scope = 'device_retry'


class DeviceInfoThrottle(UserRateThrottle):
    scope = 'device_info'

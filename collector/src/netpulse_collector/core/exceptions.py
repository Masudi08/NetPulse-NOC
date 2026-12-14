class NetpulseError(Exception):
    """Base exception for all netpulse errors."""


class ConfigurationError(NetpulseError):
    """Raised when collector settings or target inventories are invalid."""


class ProbeExecutionError(NetpulseError):
    """Raised when a network probe encounters an unrecoverable socket or OS error"""


class ProtocolFramingError(NetpulseError):
    """Raised when binary telemetry packet encoding, decoding, or CRC check fails."""

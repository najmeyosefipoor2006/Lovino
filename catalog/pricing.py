"""One source of truth for catalog cost calculations (all values in toman)."""
def estimate_service_cost(service, guest_count):
    mode = service.pricing_mode
    if mode == "auto":
        mode = "base_plus_guest" if service.service_type == "hall" else "fixed"
    if mode == "fixed":
        return service.base_price
    if service.price_per_guest is None or guest_count is None:
        return None
    per_guest = service.price_per_guest * guest_count
    if mode == "per_guest":
        return per_guest
    if mode == "base_plus_guest":
        return None if service.base_price is None else service.base_price + per_guest
    return None

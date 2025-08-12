"""
FastMCP reservation server with integrated tools.
"""
import sys
import argparse
import os
from datetime import date, datetime
from pathlib import Path
from typing import Optional, List, Dict, Any
from pydantic import Field

import json
from mcp.server.fastmcp import FastMCP

from .models.reservation import Reservation
from .storage.json_storage import JSONStorage

# Create FastMCP server
mcp = FastMCP("reservation-server")

# Global storage instance
storage = None
services_path: Optional[Path] = None



def get_storage() -> JSONStorage:
    """Get the global storage instance."""
    global storage
    if storage is None:
        raise RuntimeError("Storage not initialized")
    return storage

def _ensure_services_file() -> None:
    """Create services.json with [] if missing."""
    assert services_path is not None, "services_path not initialized"
    services_path.parent.mkdir(parents=True, exist_ok=True)
    if not services_path.exists():
        services_path.write_text("[]", encoding="utf-8")

def _read_services() -> List[Dict[str, Any]]:
    _ensure_services_file()
    try:
        return json.loads(services_path.read_text(encoding="utf-8"))
    except Exception:
        return []

def _write_services(services: List[Dict[str, Any]]) -> None:
    services_path.write_text(json.dumps(services, indent=2), encoding="utf-8")

def _generate_service_id() -> str:
    # S20250811_153012_123456 (timestamp-based)
    return "S" + datetime.utcnow().strftime("%Y%m%d_%H%M%S_%f")


@mcp.tool()
def create_reservation(
    id: str = Field(description="Unique reservation ID"),
    guest_name: str = Field(description="Name of the guest"),
    room_type: str = Field(description="Type of room (e.g., single, double, suite)"),
    check_in_date: str = Field(description="Check-in date in YYYY-MM-DD format"),
    check_out_date: str = Field(description="Check-out date in YYYY-MM-DD format"),
    total_price: float = Field(description="Total price of the reservation")
) -> str:
    """Create a new hotel reservation."""
    try:
        storage = get_storage()
        
        # Convert date strings to date objects
        check_in_date_obj = date.fromisoformat(check_in_date)
        check_out_date_obj = date.fromisoformat(check_out_date)
        
        # Create reservation object
        reservation = Reservation(
            id=id,
            guest_name=guest_name,
            room_type=room_type,
            check_in_date=check_in_date_obj,
            check_out_date=check_out_date_obj,
            total_price=total_price
        )
        
        # Save to storage
        created_reservation = storage.create_reservation(reservation)
        
        return f"Successfully created reservation: {created_reservation.model_dump_json(indent=2)}"
        
    except ValueError as e:
        return f"Validation error: {str(e)}"
    except Exception as e:
        return f"Error creating reservation: {str(e)}"


@mcp.tool()
def get_reservation(
    id: str = Field(description="Reservation ID to retrieve")
) -> str:
    """Get a reservation by ID."""
    try:
        storage = get_storage()
        
        reservation = storage.get_reservation(id)
        
        if reservation is None:
            return f"Reservation with ID '{id}' not found"
        
        return f"Reservation found: {reservation.model_dump_json(indent=2)}"
        
    except Exception as e:
        return f"Error retrieving reservation: {str(e)}"


@mcp.tool()
def update_reservation(
    id: str = Field(description="Reservation ID to update"),
    guest_name: Optional[str] = Field(default=None, description="Updated guest name"),
    room_type: Optional[str] = Field(default=None, description="Updated room type"),
    check_in_date: Optional[str] = Field(default=None, description="Updated check-in date in YYYY-MM-DD format"),
    check_out_date: Optional[str] = Field(default=None, description="Updated check-out date in YYYY-MM-DD format"),
    total_price: Optional[float] = Field(default=None, description="Updated total price")
) -> str:
    """Update an existing reservation."""
    try:
        storage = get_storage()
        
        # Check if reservation exists
        existing_reservation = storage.get_reservation(id)
        if existing_reservation is None:
            return f"Reservation with ID '{id}' not found"
        
        # Update fields with provided values or keep existing ones
        updated_guest_name = guest_name if guest_name is not None else existing_reservation.guest_name
        updated_room_type = room_type if room_type is not None else existing_reservation.room_type
        updated_check_in_date = existing_reservation.check_in_date
        updated_check_out_date = existing_reservation.check_out_date
        updated_total_price = total_price if total_price is not None else existing_reservation.total_price
        
        # Convert date strings to date objects if provided
        if check_in_date is not None:
            updated_check_in_date = date.fromisoformat(check_in_date)
        if check_out_date is not None:
            updated_check_out_date = date.fromisoformat(check_out_date)
        
        # Create updated reservation
        updated_reservation = Reservation(
            id=id,
            guest_name=updated_guest_name,
            room_type=updated_room_type,
            check_in_date=updated_check_in_date,
            check_out_date=updated_check_out_date,
            total_price=updated_total_price
        )
        
        # Update in storage
        result = storage.update_reservation(id, updated_reservation)
        
        if result is None:
            return f"Failed to update reservation with ID '{id}'"
        
        return f"Successfully updated reservation: {result.model_dump_json(indent=2)}"
        
    except ValueError as e:
        return f"Validation error: {str(e)}"
    except Exception as e:
        return f"Error updating reservation: {str(e)}"


@mcp.tool()
def delete_reservation(
    id: str = Field(description="Reservation ID to delete")
) -> str:
    """Delete a reservation by ID."""
    try:
        storage = get_storage()
        
        success = storage.delete_reservation(id)
        
        if not success:
            return f"Reservation with ID '{id}' not found"
        
        return f"Successfully deleted reservation with ID '{id}'"
        
    except Exception as e:
        return f"Error deleting reservation: {str(e)}"


@mcp.tool()
def list_reservations() -> str:
    """List all reservations."""
    try:
        storage = get_storage()
        
        reservations = storage.list_reservations()
        
        if not reservations:
            return "No reservations found"
        
        reservations_text = "All reservations:\n\n"
        for reservation in reservations:
            reservations_text += f"{reservation.model_dump_json(indent=2)}\n\n"
        
        return reservations_text.strip()
        
    except Exception as e:
        return f"Error listing reservations: {str(e)}"


@mcp.tool()
def add_service(
    reservation_id: str,
    name: str,
    description: str = "",
    price: float = 0.0,
    category: str = "",
) -> str:
    """
    Add a service to an existing reservation.
    """
    # Validate reservation exists
    if not storage or not storage.reservation_exists(reservation_id):
        return json.dumps({"error": f"Reservation '{reservation_id}' not found"}, indent=2)

    service = {
        "id": _generate_service_id(),
        "reservation_id": reservation_id,
        "name": name,
        "description": description,
        "price": float(price) if price is not None else 0.0,
        "category": category or "",
    }

    services = _read_services()
    services.append(service)
    _write_services(services)
    return json.dumps(service, indent=2)


@mcp.tool()
def list_services(reservation_id: str = "") -> str:
    """
    List all services, or filter by reservation_id if provided.
    """
    services = _read_services()
    if reservation_id:
        services = [s for s in services if str(s.get("reservation_id")) == str(reservation_id)]
    return json.dumps(services, indent=2)

@mcp.tool()
def update_service(
    service_id: str,
    name: Optional[str] = None,
    description: Optional[str] = None,
    price: Optional[float] = None,
    category: Optional[str] = None,
) -> str:
    """
    Update an existing service by Service ID.
    """
    services = _read_services()
    for s in services:
        if s.get("id") == service_id:
            if name is not None:
                s["name"] = name
            if description is not None:
                s["description"] = description
            if price is not None:
                s["price"] = float(price)
            if category is not None:
                s["category"] = category
            _write_services(services)
            return json.dumps(s, indent=2)
    return json.dumps({"error": f"Service '{service_id}' not found"}, indent=2)


@mcp.tool()
def delete_service(service_id: str) -> str:
    """
    Delete a service by Service ID.
    """
    services = _read_services()
    for idx, s in enumerate(services):
        if s.get("id") == service_id:
            deleted = services.pop(idx)
            _write_services(services)
            return json.dumps({"deleted": deleted}, indent=2)
    return json.dumps({"error": f"Service '{service_id}' not found"}, indent=2)





def main() -> None:
    """Main entry point for the FastMCP server."""
    global storage, services_path
    
    parser = argparse.ArgumentParser(description="FastMCP Reservation Server")
    parser.add_argument(
        "directory",
        help="Directory path where reservations.json will be stored"
    )
    
    args = parser.parse_args()
    
    # Validate directory path
    directory_path = Path(args.directory)
    if not directory_path.exists():
        print(f"Error: Directory '{args.directory}' does not exist", file=sys.stderr)
        sys.exit(1)
    
    if not directory_path.is_dir():
        print(f"Error: '{args.directory}' is not a directory", file=sys.stderr)
        sys.exit(1)
    
    # Initialize storage
    storage = JSONStorage(str(directory_path))
    print(f"Initialized storage at {directory_path}")

    # Initialize services path 
    services_path = directory_path / "services.json"
    _ensure_services_file()
    
    # Start the server (tools are already registered via decorators)
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main() 
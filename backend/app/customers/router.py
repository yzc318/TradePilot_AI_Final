from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy.orm import Session

from app.core.dependencies import get_session
from app.core.responses import ApiResponse, success
from app.customers.repository import CustomerRepository
from app.customers.schemas import CountryCode, CustomerCreate, CustomerOut, CustomerPage, CustomerPatch
from app.customers.service import CustomerService

router = APIRouter(prefix="/api/customer", tags=["客户"])
CustomerId = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]


def get_service(session: Annotated[Session, Depends(get_session)]) -> CustomerService:
    return CustomerService(CustomerRepository(session))


Service = Annotated[CustomerService, Depends(get_service)]


@router.get("/list", response_model=ApiResponse[CustomerPage])
def list_customers(
    request: Request,
    service: Service,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    keyword: Annotated[str | None, Query(max_length=100)] = None,
    country_code: Annotated[CountryCode | None, Query()] = None,
):
    return success(
        service.list(page=page, page_size=page_size, keyword=keyword, country_code=country_code),
        request_id=request.state.request_id,
    )


@router.post("", response_model=ApiResponse[CustomerOut])
def create_customer(request: Request, body: CustomerCreate, service: Service):
    return success(service.create(body.model_dump()), request_id=request.state.request_id)


@router.get("/{customer_id}", response_model=ApiResponse[CustomerOut])
def get_customer(request: Request, customer_id: CustomerId, service: Service):
    return success(service.get(customer_id), request_id=request.state.request_id)


@router.put("/{customer_id}", response_model=ApiResponse[CustomerOut])
def replace_customer(request: Request, customer_id: CustomerId, body: CustomerCreate, service: Service):
    return success(service.update(customer_id, body.model_dump()), request_id=request.state.request_id)


@router.patch("/{customer_id}", response_model=ApiResponse[CustomerOut])
def update_customer(request: Request, customer_id: CustomerId, body: CustomerPatch, service: Service):
    return success(service.update(customer_id, body.model_dump(exclude_unset=True)), request_id=request.state.request_id)


@router.delete("/{customer_id}", response_model=ApiResponse[dict])
def delete_customer(request: Request, customer_id: CustomerId, service: Service):
    return success(service.delete(customer_id), request_id=request.state.request_id)

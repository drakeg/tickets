from django.urls import path
from . import integration_api

app_name = "integration_api"
urlpatterns = [
    path("health/", integration_api.health, name="health"),
    path("tickets/", integration_api.list_tickets, name="tickets"),
    path("events/", integration_api.ticket_events, name="events"),
    path("tickets/<int:issue_id>/", integration_api.ticket_detail, name="ticket"),
    path("proposals/", integration_api.propose_status, name="proposals"),
    path("proposals/<int:proposal_id>/", integration_api.proposal_detail, name="proposal"),
]

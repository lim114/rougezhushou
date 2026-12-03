"""Resolve cross-page requests using the application’s registered destinations."""
from functools import cache


class NavigationRouter:
    def register(self, destinations):
        self.destinations = cache(destinations)

    def open(self, route, *args, **kwargs):
        return self.destinations()[route](*args, **kwargs)


navigation = NavigationRouter()

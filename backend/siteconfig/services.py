from .models import SiteSettings


def site():
    return SiteSettings.load()


def login_limits():
    s = site()
    return s.login_max_attempts, s.login_lock_minutes


def registrations_open():
    return site().registrations_open

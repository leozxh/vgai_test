"""Local Selenium checks for campaign popup dismissal; no live site or reports."""
import time
from urllib.parse import quote

import pytest
from selenium import webdriver
from selenium.webdriver.common.by import By

from businessView.appView import AppView
from common.caps import DriverManager, _resolve_local_chrome_service
from common.common_fun import Common


_BLACK_FRIDAY_POPUP = '''
  <div class="campaign-popup-overlay" data-state="open"
       style="position:fixed;inset:0;z-index:99;background:#0008"></div>
  <div class="campaign-popup-dialog" role="dialog" data-state="open"
       style="position:fixed;top:20%;left:20%;z-index:100;background:white">
    <h2 class="campaign-popup-title">Black Friday: Up to 70% Off</h2>
    <button aria-label="Close campaign popup"
            data-ga-action-name="campaign_popup_dismiss"
            onclick="document.querySelector('.campaign-popup-overlay').remove();this.closest('.campaign-popup-dialog').remove()">×</button>
  </div>
'''

_CHRISTMAS_POPUP = _BLACK_FRIDAY_POPUP.replace(
    '<h2 class="campaign-popup-title">Black Friday: Up to 70% Off</h2>',
    '<button data-ga-action-name="christmas_popup_cta">Get the Deal</button>'
    '<button data-ga-action-name="campaign_popup_page_holiday" aria-label="Holiday Sale"></button>',
)


@pytest.fixture
def browser(monkeypatch):
    for name in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy'):
        monkeypatch.delenv(name, raising=False)
    options = DriverManager()._build_chrome_options()
    options.add_argument('--headless=new')
    driver = webdriver.Chrome(service=_resolve_local_chrome_service(), options=options)
    driver.set_page_load_timeout(10)
    try:
        yield driver
    finally:
        driver.quit()


def test_black_friday_popup_uses_its_own_close_button(browser):
    """Only the identified campaign popup should be dismissed."""
    browser.get('data:text/html;charset=utf-8,' + quote(
        '<button id="login">Log In</button>' + _BLACK_FRIDAY_POPUP
    ))
    assert Common(browser).dismiss_black_friday_popup()
    assert not browser.find_elements(By.CSS_SELECTOR, '.campaign-popup-overlay')
    assert browser.find_element(By.ID, 'login').is_displayed()


def test_no_popup_check_is_fast_and_does_not_change_page(browser):
    browser.get('data:text/html;charset=utf-8,' + quote('<button id="login">Log In</button>'))
    browser.implicitly_wait(2)
    started = time.monotonic()
    assert not Common(browser).dismiss_black_friday_popup()
    assert time.monotonic() - started < 0.7
    assert browser.find_element(By.ID, 'login').is_displayed()


def test_non_black_friday_dialog_is_not_closed(browser):
    html = _BLACK_FRIDAY_POPUP.replace('Black Friday: Up to 70% Off', 'Other campaign')
    browser.get('data:text/html;charset=utf-8,' + quote(html))
    assert not Common(browser).dismiss_black_friday_popup()
    assert browser.find_elements(By.CSS_SELECTOR, '.campaign-popup-overlay')


def test_app_click_closes_popup_instead_of_clicking_through_overlay(browser):
    html = '<button id="target" onclick="this.dataset.clicked=1">Go</button>' + _BLACK_FRIDAY_POPUP
    browser.get('data:text/html;charset=utf-8,' + quote(html))
    target = browser.find_element(By.ID, 'target')
    assert AppView(browser).safe_click_element(target, 'target')
    assert target.get_attribute('data-clicked') == '1'
    assert not browser.find_elements(By.CSS_SELECTOR, '.campaign-popup-overlay')


@pytest.mark.parametrize('popup', [
    pytest.param(_CHRISTMAS_POPUP, id='christmas-slide'),
    pytest.param(_CHRISTMAS_POPUP.replace(
        '<button data-ga-action-name="christmas_popup_cta">Get the Deal</button>',
        '<h2>AI Video Edit Is Here</h2>',
    ), id='rotated-slide'),
])
def test_christmas_campaign_is_closed_before_navigation(browser, popup):
    html = '<button id="target" onclick="this.dataset.clicked=1">Go</button>' + popup
    browser.get('data:text/html;charset=utf-8,' + quote(html))
    target = browser.find_element(By.ID, 'target')
    assert AppView(browser).safe_click_element(target, 'target')
    assert target.get_attribute('data-clicked') == '1'
    assert not browser.find_elements(By.CSS_SELECTOR, '.campaign-popup-overlay')


def test_popup_appearing_between_check_and_click_is_closed_then_retried(browser):
    """A delayed popup should trigger one real retry, not a JS click-through."""
    browser.get('data:text/html;charset=utf-8,' + quote(
        '<button id="target" onclick="this.dataset.clicked=1">Go</button>'
    ))
    target = browser.find_element(By.ID, 'target')

    class DelayedOverlayElement:
        inserted = False

        def click(self):
            if not self.inserted:
                browser.execute_script(
                    "document.body.insertAdjacentHTML('beforeend', arguments[0]);",
                    _BLACK_FRIDAY_POPUP,
                )
                self.inserted = True
            target.click()

    Common(browser).click_with_black_friday_dismissal(DelayedOverlayElement())
    assert target.get_attribute('data-clicked') == '1'
    assert not browser.find_elements(By.CSS_SELECTOR, '.campaign-popup-overlay')


def test_other_overlay_is_not_bypassed_by_javascript_click(browser):
    html = '''
      <button id="target" onclick="this.dataset.clicked=1">Go</button>
      <div class="other-overlay" style="position:fixed;inset:0;z-index:99"></div>
    '''
    browser.get('data:text/html;charset=utf-8,' + quote(html))
    target = browser.find_element(By.ID, 'target')
    assert not AppView(browser).safe_click_element(target, 'target')
    assert target.get_attribute('data-clicked') is None
    assert browser.find_elements(By.CSS_SELECTOR, '.other-overlay')

"""Run against a disposable local build only."""
from playwright.sync_api import sync_playwright, expect
import os

with sync_playwright() as pw:
    opts = {'executable_path': os.environ['CHROME']} if 'CHROME' in os.environ else {'channel': 'chrome'}
    browser = pw.chromium.launch(**opts)
    page = browser.new_page(viewport={'width': 1366, 'height': 920}, base_url='http://127.0.0.1:10000')
    page.set_default_timeout(5000)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    def snap(name):
        if os.getenv('PREVIEW'):
            page.screenshot(path=name+'.png', full_page=True)
    def press(label):
        page.get_by_role('button', name=label, exact=True).click()
    def visible(label):
        expect(page.get_by_text(label, exact=True).first).to_be_visible()
    def switch(role):
        with page.expect_response('**/api/session'):
            page.get_by_label('Switch role').select_option(role)
        expect(page.locator('#root')).not_to_have_attribute('inert', '')
    def fits():
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    try:
        page.goto('/')
        visible('Choose your role')
        snap('entry')
        page.get_by_role('button', name='Admin ·').click()
        visible('Campaigns')
        snap('dashboard')
        press('Map: Feni')
        visible('In distribution')
        switch('NGO')
        press('Approve')
        visible('1 / 2')
        switch('Bank')
        press('Approve')
        visible('2 / 2')
        press('Switch to Admin')
        press('Approvals')
        press('Release payment')
        visible('EXECUTED')
        press('View receipt')
        with page.expect_download() as dl:
            press('Download record')
        assert 'PaymentExecuted' in dl.value.path().read_text()
        press('Close')
        page.set_viewport_size({'width':375, 'height':812})
        fits()
        switch('Volunteer')
        page.get_by_label('Campaign', exact=True).select_option('SYLHET')
        page.get_by_label('Priority').select_option('Urgent')
        press('Submit report')
        visible('FIELD-001')
        fits()
        switch('Admin')
        visible('Campaigns')
        fits()
        snap('mobile')
        press('Households')
        press('Register household')
        visible('Household FIELD-001')
        switch('Donor')
        press('Simulate donation')
        visible('Funding target met. Donations are closed for this campaign.')
        fits()
        switch('Admin')
        press('Finalize region')
        visible('Region finalized. Payments can now be proposed.')
        press('Households')
        page.get_by_role('button',name='Propose payment').first.click()
        visible('PENDING')
        switch('NGO')
        press('Reject')
        visible('REJECTED')
        press('Explorer')
        page.get_by_label('Search events').fill('PaymentExecuted')
        expect(page.locator('.entry')).to_have_count(1)
        fits()
        press('End session')
        visible('Choose your role')
        fits()
        assert not errors, errors
        print('5 roles, map, payment, receipt, registration, donation, finalization, rejection, explorer and mobile layout passed')
    except Exception:
        print(errors,page.locator('body').inner_text()[:1200])
        snap('failure')
        raise
    finally:
        browser.close()

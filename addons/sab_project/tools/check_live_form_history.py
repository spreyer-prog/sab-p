"""Read-only browser acceptance for native history in synthetic CI forms."""


def exercise_form_history(page, expect, evidence, marker, name):
    form = page.locator('.o_form_view:visible').last
    history = form.locator('details.o_sab_form_history')
    expect(history).to_have_count(1)
    summary = history.locator('summary')
    expect(summary).to_be_visible()
    chatter = history.locator('.o-mail-Form-chatter')
    expect(chatter).to_have_count(1)
    expect(chatter).to_be_hidden()
    assert history.evaluate('(node) => !node.open'), 'History must start collapsed'
    expect(form.locator('.o-mail-Form-chatter.o-aside:visible')).to_have_count(0)

    summary.click()
    expect(chatter).to_be_visible()
    expect(chatter.get_by_text(marker, exact=True)).to_be_visible()
    expect(chatter.locator('.o-mail-Chatter-logNote')).to_be_visible()
    expect(chatter.locator('.o-mail-Chatter-sendMessage')).to_be_visible()
    assert history.evaluate('''(node) => {
        const bg = node.closest('.o_form_sheet_bg');
        const sheet = bg && bg.querySelector('.o_form_sheet');
        if (!sheet) return false;
        const body = sheet.getBoundingClientRect();
        const log = node.getBoundingClientRect();
        const native = node.querySelector('.o-mail-Form-chatter').getBoundingClientRect();
        return log.top >= body.bottom - 2 && log.width >= body.width - 2 &&
            native.width >= log.width - 2 && native.right <= log.right + 2;
    }'''), 'History must be below the form at full sheet width'
    expect(form.locator('.o-mail-Form-chatter.o-aside:visible')).to_have_count(0)
    page.screenshot(path=str(evidence / f'form-history-{name}-open.png'), full_page=True)

    summary.click()
    expect(chatter).to_be_hidden()
    expect(summary).to_be_visible()
    assert history.evaluate('(node) => !node.open')
    print(f'LIVE_FORM_HISTORY_PASS: {name}, collapsed, native note visible, message buttons retained, below full sheet')

"""
BESS Sizing Calculator — single-file app
Run:  pip install flask
      python bess_app.py
Open: http://localhost:5050
"""

from flask import Flask, request, jsonify
import math, traceback

app = Flask(__name__)

# ── Degradation table (BESS inputs sheet, rows 21-46) ─────────────────────────
# (SOH, DC_RTE, charge_grouping_eff, discharge_grouping_eff)
DEGRADATION_TABLE = {
    1:  (1.0000, 0.9550, 0.9748, 0.9797),
    2:  (0.9519, 0.9536, 0.9741, 0.9790),
    3:  (0.9309, 0.9530, 0.9736, 0.9786),
    4:  (0.9134, 0.9524, 0.9733, 0.9783),
    5:  (0.8978, 0.9518, 0.9730, 0.9781),
    6:  (0.8836, 0.9513, 0.9727, 0.9778),
    7:  (0.8702, 0.9508, 0.9724, 0.9775),
    8:  (0.8575, 0.9503, 0.9721, 0.9772),
    9:  (0.8454, 0.9497, 0.9716, 0.9770),
    10: (0.8337, 0.9492, 0.9714, 0.9767),
    11: (0.8224, 0.9487, 0.9711, 0.9764),
    12: (0.8115, 0.9481, 0.9707, 0.9762),
    13: (0.8009, 0.9476, 0.9704, 0.9759),
    14: (0.7905, 0.9470, 0.9699, 0.9756),
    15: (0.7803, 0.9465, 0.9696, 0.9753),
    16: (0.7703, 0.9459, 0.9693, 0.9750),
    17: (0.7605, 0.9453, 0.9689, 0.9747),
    18: (0.7509, 0.9447, 0.9685, 0.9744),
    19: (0.7414, 0.9440, 0.9680, 0.9740),
    20: (0.7320, 0.9434, 0.9676, 0.9737),
    21: (0.7228, 0.9427, 0.9672, 0.9734),
    22: (0.7228 - 0.0092,     0.9392, 0.9667, 0.9716),
    23: (0.7228 - 0.0092 * 2, 0.9383, 0.9662, 0.9711),
    24: (0.7228 - 0.0092 * 3, 0.9373, 0.9657, 0.9706),
    25: (0.7228 - 0.0092 * 4, 0.9363, 0.9652, 0.9701),
    26: (0.7228 - 0.0092 * 5, 0.9353, 0.9647, 0.9695),
}

def get_degradation(yr):
    if yr in DEGRADATION_TABLE:
        return DEGRADATION_TABLE[yr]
    soh = max(0, DEGRADATION_TABLE[26][0] - (yr - 26) * 0.0092)
    return (soh, 0.9353, 0.9647, 0.9695)

# ── Calculations ───────────────────────────────────────────────────────────────

def compute_sizing(p):
    fat_sat  = p['fat_sat_loss']
    dc       = p['dc_cable_loss']
    pcs      = p['pcs_loss']
    ac_lt    = p['ac_lt_cable_loss']
    idt      = p['idt_loss']
    mv       = p['mv_cable_loss']
    pxfmr    = p['pwr_xfmr_loss']
    txl      = p['tx_line_loss']
    unavail  = p['unavailability']
    aux      = p['aux_loss']
    dod      = p['dod']
    aug_yr   = int(p['aug_year'])
    e_cap    = p['power_poi'] * 4
    e_req    = p['energy_req_pct']

    soh_aug, _, _, dis_grp_aug = get_degradation(aug_yr)

    # Sizing!E18 = PRODUCT(E9:E17) — all AC-side efficiency factors
    e18 = dc * pcs * ac_lt * idt * mv * pxfmr * txl * unavail * aux

    i8  = e_cap * e_req                          # Energy req at PoC
    i9  = soh_aug * e18 * dis_grp_aug            # Sizing factor
    i10 = i8 / i9 if i9 else 0                  # DC-side energy req

    i11 = 1 - dod                                # DOD uncertainty loss
    i12 = 1 - i11                                # DOD factor
    i13 = 1 - fat_sat                            # FAT-SAT loss
    i14 = 1 - i13                                # FAT-SAT factor
    i15 = i10 / (i12 * i14) if (i12 * i14) else 0  # Final DC energy

    i16 = p['container_size']
    i17 = math.ceil(i15 / i16) if i16 else 0
    i18 = i17 * i16

    chg_eff  = DEGRADATION_TABLE[1][1] * dc * pcs * ac_lt * idt * mv
    dis_eff  = dc * pcs * ac_lt * idt * mv * pxfmr * txl
    rte      = chg_eff * dis_eff

    return dict(
        energy_cap_poc     = round(i8,   4),
        sizing_factor      = round(i9,   6),
        energy_dc_side     = round(i10,  4),
        dod_uncertainty    = round(i11,  4),
        dod_factor         = round(i12,  4),
        fat_sat_loss       = round(i13,  4),
        fat_sat_factor     = round(i14,  4),
        final_energy_dc    = round(i15,  4),
        container_size     = round(i16,  4),
        total_containers   = i17,
        initial_capacity   = round(i18,  4),
        spare_containers   = 1,
        rte_pct            = round(rte     * 100, 3),
        charge_eff_pct     = round(chg_eff * 100, 3),
        discharge_eff_pct  = round(dis_eff * 100, 3),
        e18                = round(e18, 6),
    )

def compute_yearly(p, with_aug=True):
    fat_sat  = p['fat_sat_loss']
    dc       = p['dc_cable_loss']
    pcs      = p['pcs_loss']
    ac_lt    = p['ac_lt_cable_loss']
    idt      = p['idt_loss']
    mv       = p['mv_cable_loss']
    pxfmr    = p['pwr_xfmr_loss']
    txl      = p['tx_line_loss']
    unavail  = p['unavailability']
    aux      = p['aux_loss']
    dod      = p['dod']
    aug_yr   = int(p['aug_year'])
    e_cap    = p['power_poi'] * 4
    e_req    = p['energy_req_pct']
    c_size   = p['container_size']

    s = compute_sizing(p)
    base_cont = s['total_containers']

    # Augmentation schedule: aug i fires at year aug_yr*(i+1)
    aug_schedule = {}
    if with_aug:
        years = p.get('aug_years', [])
        containers = p.get('aug_containers', [])

        for yr, nc in zip(years, containers):
            if nc > 0 and 1 <= yr <= 26:
                aug_schedule[yr] = nc

    # Fixed path products (same every year — only grouping effs vary)
    path_dis = dc * pcs * ac_lt * idt * mv * pxfmr * txl   # E2..K2 without grp eff
    path_chg = dc * pcs * ac_lt * idt * mv                  # E2..I2 without grp eff

    guarantee = e_cap * e_req
    cumul_aug = 0
    rows = []

    for yr in range(1, 27):
        soh, dc_rte, chg_grp, dis_grp = get_degradation(yr)
        if yr in aug_schedule:
            cumul_aug += aug_schedule[yr]

        total_cont = base_cont + cumul_aug
        bess_mwh   = total_cont * c_size
        eff_soh    = 1.0 if yr == 1 else soh

        dc_deg   = bess_mwh * eff_soh * fat_sat * dis_grp
        usable   = dc_deg * dod
        k_dis    = path_dis * dis_grp
        l_chg    = path_chg * chg_grp
        chargeable  = usable / l_chg if l_chg else 0
        discharg_poc = usable * k_dis * unavail * aux
        discharg_nua = usable * k_dis
        rte          = l_chg * k_dis

        rows.append(dict(
            year              = yr,
            year_end          = yr - 1,
            bess_sizing       = round(bess_mwh,    3),
            soh_pct           = round(soh * 100,   2),
            container_eff_pct = round(dc_rte * 100,3),
            eff_soh           = round(eff_soh,     4),
            chg_grp_eff       = round(chg_grp,     4),
            dis_grp_eff       = round(dis_grp,     4),
            dc_degraded       = round(dc_deg,      3),
            usable_capacity   = round(usable,      3),
            discharge_eff     = round(k_dis,       4),
            charge_eff        = round(l_chg,       4),
            chargeable_poc    = round(chargeable,  3),
            dischargeable_poc = round(discharg_poc,3),
            dischargeable_nua = round(discharg_nua,3),
            rte_pct           = round(rte * 100,   3),
            guarantee_mwh     = round(guarantee,   3),
        ))
    return rows

def compute_summary(p):
    s    = compute_sizing(p)
    yaug = compute_yearly(p, with_aug=True)
    yno  = compute_yearly(p, with_aug=False)
    return dict(
        container_rating   = round(s['container_size'], 4),
        total_containers   = s['total_containers'],
        initial_capacity   = round(s['initial_capacity'], 3),
        energy_at_poc      = round(s['energy_cap_poc'], 3),
        rte_pct            = round(s['rte_pct'], 3),
        max_dod_pct        = round(p['dod'] * 100, 1),
        total_aug_mwh      = round(sum(r['bess_sizing'] for r in yaug), 1),
        total_no_aug_mwh   = round(sum(r['bess_sizing'] for r in yno),  1),
        energy_cap_nominal = round(p['power_poi'] * 4, 1),
    )

def optimise_aug_years(p):
    """
    For each augmentation (defined only by container count), find the latest
    year in 1-26 where the dischargeable_poc first falls BELOW the guarantee.
    Augmentations fire sequentially: aug i cannot be earlier than aug i-1 + 1.
    Returns list of optimal years (0 if that augmentation has 0 containers).
    """
    containers = p.get('aug_containers', [])
    # Filter to active augmentations (containers > 0)
    active = [(i, nc) for i, nc in enumerate(containers) if nc > 0]

    guarantee = p['power_poi'] * 4 * p['energy_req_pct']

    # Build base p without any augmentation schedule to find degradation years
    base_p = dict(p)
    base_p['aug_years'] = [0]*5
    base_p['aug_containers'] = [0]*5

    # Simulate year-by-year to find when capacity dips below guarantee
    # For each aug slot: simulate with all prior augs placed at their optimal year,
    # find the latest year the system meets guarantee WITHOUT this aug,
    # then place it at year after first failure.

    optimal_years = [0] * 5
    current_aug_schedule = {}  # yr -> containers

    for slot_idx, (orig_idx, nc) in enumerate(active):
        # Build p with already-optimised augs placed
        test_p = dict(p)
        test_p['aug_years']      = [0]*5
        test_p['aug_containers'] = [0]*5

        # inject already-decided augs
        for yr, cnt in current_aug_schedule.items():
            # find an empty slot
            for s in range(5):
                if test_p['aug_containers'][s] == 0:
                    test_p['aug_years'][s]      = yr
                    test_p['aug_containers'][s] = cnt
                    break

        rows = compute_yearly(test_p, with_aug=True)

        # Find first year where dischargeable_poc < guarantee
        # Augmentation should fire at that year (or the latest year before breach)
        min_start = 1
        if current_aug_schedule:
            min_start = max(current_aug_schedule.keys()) + 1

        opt_yr = None
        for row in rows:
            yr = row['year']
            if yr < min_start:
                continue
            if row['dischargeable_poc'] < row['guarantee_mwh']:
                opt_yr = yr
                break

        if opt_yr is None:
            opt_yr = 26  # never dips below — place at end

        optimal_years[orig_idx] = opt_yr
        current_aug_schedule[opt_yr] = nc

    return optimal_years

# ── Routes ─────────────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return HTML_PAGE

def _build_params(data):
    aug_containers = [
        int(data.get('aug1_containers', 0)),
        int(data.get('aug2_containers', 0)),
        int(data.get('aug3_containers', 0)),
        int(data.get('aug4_containers', 0)),
        int(data.get('aug5_containers', 0)),
    ]
    p = dict(
        power_poi        = float(data['power_poi']),
        energy_req_pct   = float(data['energy_req_pct']),
        container_size   = float(data['container_size']),
        aug_year         = int(data.get('aug_year', 3)),
        fat_sat_loss     = float(data['fat_sat_loss']),
        dod              = float(data['dod']),
        dc_cable_loss    = float(data['dc_cable_loss']),
        pcs_loss         = float(data['pcs_loss']),
        ac_lt_cable_loss = float(data['ac_lt_cable_loss']),
        idt_loss         = float(data['idt_loss']),
        mv_cable_loss    = float(data['mv_cable_loss']),
        pwr_xfmr_loss    = float(data['pwr_xfmr_loss']),
        tx_line_loss     = float(data['tx_line_loss']),
        unavailability   = float(data['unavailability']),
        aux_loss         = float(data['aux_loss']),
        aug_containers   = aug_containers,
        aug_years        = [0]*5,   # will be filled by optimiser
    )
    # Run optimiser to determine best years
    opt_years = optimise_aug_years(p)
    p['aug_years'] = opt_years
    return p, opt_years

@app.route('/calculate', methods=['POST'])
def calculate():
    try:
        data = request.get_json(force=True, silent=True)
        if not data:
            return jsonify({'success': False, 'error': 'No JSON received'}), 400

        p, opt_years = _build_params(data)

        return jsonify(dict(
            success        = True,
            sizing         = compute_sizing(p),
            yearly_aug     = compute_yearly(p, with_aug=True),
            yearly_no      = compute_yearly(p, with_aug=False),
            summary        = compute_summary(p),
            opt_aug_years  = opt_years,
        ))

    except Exception as e:
        return jsonify({'success': False, 'error': str(e), 'trace': traceback.format_exc()}), 500


@app.route('/export', methods=['POST'])
def export_excel():
    """Generate a formatted Excel workbook and return it as a download."""
    try:
        import io
        import openpyxl
        from openpyxl.styles import (PatternFill, Font, Alignment, Border, Side,
                                     numbers as xlnumbers)
        from openpyxl.utils import get_column_letter

        data = request.get_json(force=True, silent=True)
        if not data:
            return jsonify({'success': False, 'error': 'No JSON received'}), 400

        p, opt_years = _build_params(data)
        sizing   = compute_sizing(p)
        ya       = compute_yearly(p, with_aug=True)
        yn       = compute_yearly(p, with_aug=False)
        summary  = compute_summary(p)

        wb = openpyxl.Workbook()

        # ── Colour palette ──────────────────────────────────────────────────────
        C_HEADER_FILL  = PatternFill('solid', fgColor='1A3A9C')
        C_SUBHDR_FILL  = PatternFill('solid', fgColor='2563EB')
        C_ALT_FILL     = PatternFill('solid', fgColor='EEF2F7')
        C_RED_FILL     = PatternFill('solid', fgColor='FEE2E2')
        C_GREEN_FILL   = PatternFill('solid', fgColor='D1FAE5')
        C_TITLE_FONT   = Font(name='Calibri', bold=True, size=13, color='FFFFFF')
        C_HDR_FONT     = Font(name='Calibri', bold=True, size=10, color='FFFFFF')
        C_BOLD         = Font(name='Calibri', bold=True, size=10)
        C_NORMAL       = Font(name='Calibri', size=10)
        C_BLUE         = Font(name='Calibri', bold=True, size=10, color='1A56DB')
        C_RED_FONT     = Font(name='Calibri', bold=True, size=10, color='DC2626')
        C_GREEN_FONT   = Font(name='Calibri', bold=True, size=10, color='059669')
        thin           = Side(style='thin', color='C8D2E0')
        BORDER         = Border(left=thin, right=thin, top=thin, bottom=thin)
        CENTER         = Alignment(horizontal='center', vertical='center', wrap_text=True)
        RIGHT          = Alignment(horizontal='right',  vertical='center')
        LEFT           = Alignment(horizontal='left',   vertical='center')

        def hdr_cell(ws, row, col, val):
            c = ws.cell(row=row, column=col, value=val)
            c.fill   = C_HEADER_FILL
            c.font   = C_HDR_FONT
            c.border = BORDER
            c.alignment = CENTER
            return c

        def title_row(ws, row, text, ncols):
            ws.merge_cells(start_row=row, start_column=1,
                           end_row=row, end_column=ncols)
            c = ws.cell(row=row, column=1, value=text)
            c.fill = C_SUBHDR_FILL
            c.font = C_TITLE_FONT
            c.alignment = LEFT
            c.border = BORDER

        def data_cell(ws, row, col, val, num_fmt=None, bold=False,
                      fill=None, font=None):
            c = ws.cell(row=row, column=col, value=val)
            c.font   = font if font else (C_BOLD if bold else C_NORMAL)
            c.border = BORDER
            c.alignment = RIGHT
            if fill:  c.fill = fill
            if num_fmt: c.number_format = num_fmt
            return c

        # ── Sheet 1: Summary ────────────────────────────────────────────────────
        ws1 = wb.active
        ws1.title = 'Summary'
        ws1.sheet_view.showGridLines = False
        ws1.column_dimensions['A'].width = 36
        ws1.column_dimensions['B'].width = 20

        title_row(ws1, 1, '⚡  BESS Sizing Calculator — Summary', 2)
        ws1.row_dimensions[1].height = 28

        kpis = [
            ('Container Rating (MWh)',   summary['container_rating'],  '0.0000'),
            ('Total Containers (nos)',    summary['total_containers'],  '0'),
            ('Initial DC Capacity (MWh)',summary['initial_capacity'],  '0.000'),
            ('Energy at PoC (MWh)',      summary['energy_at_poc'],     '0.000'),
            ('RTE at PoI (%)',           summary['rte_pct'],           '0.000'),
            ('Max DoD (%)',              summary['max_dod_pct'],       '0.0'),
            ('Power at PoI (MW)',        p['power_poi'],               '0.0'),
            ('Energy Req. Factor',       p['energy_req_pct'],          '0.0000'),
        ]
        for i, (lbl, val, fmt) in enumerate(kpis):
            r = i + 2
            c = ws1.cell(row=r, column=1, value=lbl)
            c.font = C_BOLD; c.border = BORDER; c.alignment = LEFT
            if i % 2 == 0: c.fill = C_ALT_FILL
            data_cell(ws1, r, 2, val, fmt, bold=True,
                      fill=C_ALT_FILL if i % 2 == 0 else None, font=C_BLUE)

        # Augmentation schedule
        r = len(kpis) + 3
        ws1.cell(row=r, column=1, value='Optimised Augmentation Schedule').font = C_BOLD
        r += 1
        hdr_cell(ws1, r, 1, 'Augmentation')
        hdr_cell(ws1, r, 2, 'Containers Added')
        ws1.merge_cells(start_row=r, start_column=1, end_row=r, end_column=1)

        aug_labels = ['Aug 1','Aug 2','Aug 3','Aug 4','Aug 5']
        for i, (nc, yr) in enumerate(zip(p['aug_containers'], opt_years)):
            if nc > 0:
                r += 1
                fill = C_ALT_FILL if i % 2 == 0 else None
                c1 = ws1.cell(row=r, column=1,
                              value=f'{aug_labels[i]}  —  Year {yr}')
                c1.font = C_NORMAL; c1.border = BORDER; c1.alignment = LEFT
                if fill: c1.fill = fill
                data_cell(ws1, r, 2, nc, '0', fill=fill)

        # ── Sheet 2: Sizing Detail ───────────────────────────────────────────────
        ws2 = wb.create_sheet('Sizing Detail')
        ws2.sheet_view.showGridLines = False
        ws2.column_dimensions['A'].width = 42
        ws2.column_dimensions['B'].width = 22

        title_row(ws2, 1, '⚡  Sizing Step-by-Step', 2)
        ws2.row_dimensions[1].height = 28

        steps = [
            ('Requirement of Energy at PoC (MWh)',                  sizing['energy_cap_poc'],     '0.0000'),
            ('Sizing Factor  (SOH × AC losses × dis.grp.eff)',      sizing['sizing_factor'],      '0.000000'),
            ('Energy Required at DC Side (MWh)',                     sizing['energy_dc_side'],     '0.0000'),
            ('DoD Uncertainty Loss',                                  sizing['dod_uncertainty'],    '0.0000'),
            ('DoD Factor',                                            sizing['dod_factor'],         '0.0000'),
            ('FAT-SAT Degradation Loss',                              sizing['fat_sat_loss'],       '0.0000'),
            ('FAT-SAT Sizing Factor',                                 sizing['fat_sat_factor'],     '0.0000'),
            ('Final DC Storage Required (MWh)',                       sizing['final_energy_dc'],    '0.0000'),
            ('Single Container Size (MWh)',                           sizing['container_size'],     '0.0000'),
            ('Containers Required — ROUNDUP (nos)',                   sizing['total_containers'],   '0'),
            ('Initial BESS Capacity (MWh)',                           sizing['initial_capacity'],   '0.0000'),
            ('Round Trip Efficiency at PoI (%)',                      sizing['rte_pct'],            '0.000'),
            ('Charging Efficiency (%)',                               sizing['charge_eff_pct'],     '0.000'),
            ('Discharging Efficiency (%)',                            sizing['discharge_eff_pct'],  '0.000'),
            ('Combined AC Losses E18',                               sizing['e18'],                '0.000000'),
        ]
        hdr_cell(ws2, 2, 1, 'Parameter')
        hdr_cell(ws2, 2, 2, 'Value')
        for i, (lbl, val, fmt) in enumerate(steps):
            r = i + 3
            fill = C_ALT_FILL if i % 2 == 0 else None
            c1 = ws2.cell(row=r, column=1, value=f'{i+1}. {lbl}')
            c1.font = C_NORMAL; c1.border = BORDER; c1.alignment = LEFT
            if fill: c1.fill = fill
            data_cell(ws2, r, 2, val, fmt, bold=True,
                      fill=fill, font=C_BLUE)

        # ── Helper to write yearly table ─────────────────────────────────────────
        COLS = [
            ('Year',                    'year',              '0'),
            ('Year End',                'year_end',          '0'),
            ('BESS Sizing (MWh)',       'bess_sizing',       '0.000'),
            ('SOH (%)',                 'soh_pct',           '0.00'),
            ('Container Eff (%)',       'container_eff_pct', '0.000'),
            ('Eff. SOH',                'eff_soh',           '0.0000'),
            ('Chg Grp Eff',             'chg_grp_eff',       '0.0000'),
            ('Dis Grp Eff',             'dis_grp_eff',       '0.0000'),
            ('DC Degraded (MWh)',       'dc_degraded',       '0.000'),
            ('Usable Capacity (MWh)',   'usable_capacity',   '0.000'),
            ('Charge Eff',              'charge_eff',        '0.0000'),
            ('Discharge Eff',           'discharge_eff',     '0.0000'),
            ('Chargeable PoC (MWh)',    'chargeable_poc',    '0.000'),
            ('Dischargeable PoC (MWh)', 'dischargeable_poc', '0.000'),
            ('Dis. w/o UA (MWh)',       'dischargeable_nua', '0.000'),
            ('RTE (%)',                 'rte_pct',           '0.000'),
            ('Guarantee (MWh)',         'guarantee_mwh',     '0.000'),
        ]

        def write_yearly(ws, rows, title_text):
            ws.sheet_view.showGridLines = False
            ncols = len(COLS)
            title_row(ws, 1, title_text, ncols)
            ws.row_dimensions[1].height = 28
            for ci, (hdr, _, _) in enumerate(COLS, 1):
                hdr_cell(ws, 2, ci, hdr)
                ws.column_dimensions[get_column_letter(ci)].width = max(14, len(hdr) + 2)
            for ri, row in enumerate(rows):
                r = ri + 3
                fill_base = C_ALT_FILL if ri % 2 == 0 else None
                for ci, (_, key, fmt) in enumerate(COLS, 1):
                    val = row[key]
                    if key == 'dischargeable_poc':
                        if val < row['guarantee_mwh']:
                            data_cell(ws, r, ci, val, fmt, fill=C_RED_FILL, font=C_RED_FONT)
                        else:
                            data_cell(ws, r, ci, val, fmt, fill=C_GREEN_FILL, font=C_GREEN_FONT)
                    else:
                        data_cell(ws, r, ci, val, fmt,
                                  fill=fill_base,
                                  font=C_BLUE if key == 'year' else None)

        ws3 = wb.create_sheet('Yearly + Augmentation')
        write_yearly(ws3, ya, '⚡  Yearly Performance — With Augmentation')

        ws4 = wb.create_sheet('Yearly (No Augmentation)')
        write_yearly(ws4, yn, '⚡  Yearly Performance — No Augmentation')

        # ── Stream workbook ──────────────────────────────────────────────────────
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)

        from flask import send_file
        return send_file(
            buf,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name='BESS_Simulation_Results.xlsx'
        )

    except Exception as e:
        return jsonify({'success': False, 'error': str(e),
                        'trace': traceback.format_exc()}), 500

# ── Embedded HTML (no templates folder needed) ─────────────────────────────────

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>BESS Sizing Calculator</title>
<!-- Trebuchet MS is a system font, no external import needed -->
<style>
:root{
  --primary:#00c4b4;--primary-light:#4df7e8;--primary-dark:#7b2ff7;
  --accent:#8a2be2;--accent-light:#a855f7;
  --success:#00c4b4;--warning:#7b2ff7;--danger:#ef4444;
  --bg:#ffffff;--surf:#ffffff;--surf-alt:#f4f0ff;--surf-2:#ede9ff;
  --bdr:#c4b5fd;--bdr-2:#a78bfa;
  --text:#000000;--text-secondary:#1a0040;--text-tertiary:#5b21b6;
  --mono:'Trebuchet MS',Trebuchet,sans-serif;--sans:'Trebuchet MS',Trebuchet,sans-serif;
  --shadow-sm:0 1px 3px rgba(0,196,180,.12),0 1px 2px rgba(0,196,180,.08);
  --shadow-md:0 4px 12px rgba(0,196,180,.15),0 2px 4px rgba(0,196,180,.08);
  --shadow-lg:0 10px 30px rgba(123,47,247,.15),0 4px 8px rgba(0,196,180,.1);
}
*{box-sizing:border-box;margin:0;padding:0}
html{scroll-behavior:smooth}
body{background:var(--bg);color:var(--text);font-family:var(--sans);min-height:100vh;overflow-x:hidden;-webkit-font-smoothing:antialiased}

/* HEADER */
header{
  background:linear-gradient(135deg,#0d0a1f 0%,#1a0050 50%,#0a2a4a 100%);
  border-bottom:1px solid rgba(255,255,255,.08);
  padding:0 32px;
  box-shadow:0 2px 20px rgba(0,0,0,.25);
  position:sticky;top:0;z-index:200;
}
.hdr{display:flex;align-items:center;gap:18px;height:72px;max-width:1700px;margin:0 auto}
.logo-wrap{
  background:#0d0a1f;
  border:1px solid rgba(0,196,180,.3);
  border-radius:12px;
  width:50px;
  height:50px;
  display:flex;
  align-items:center;
  justify-content:center;
  flex-shrink:0;
  overflow:hidden;
  backdrop-filter:blur(8px);
  box-shadow:0 2px 12px rgba(0,0,0,.2);
}
.logo-wrap img{width:40px;height:40px;object-fit:contain}
.htitle{font-size:17px;font-weight:800;letter-spacing:-.4px;color:#ffffff;line-height:1.1}
.hsub{font-size:11px;color:rgba(255,255,255,.55);font-weight:400;margin-top:2px;letter-spacing:.02em}
.hdr-divider{width:1px;height:32px;background:rgba(255,255,255,.15);margin:0 8px}
.hbadge{
  font-size:11px;color:rgba(255,255,255,.9);padding:5px 13px;
  background:linear-gradient(135deg,rgba(249,115,22,.25),rgba(249,115,22,.12));
  border:1px solid rgba(249,115,22,.4);border-radius:20px;font-weight:600;letter-spacing:.04em;white-space:nowrap;
}
.hstatus{margin-left:auto;display:flex;align-items:center;gap:10px}
.hstatus-dot{width:7px;height:7px;border-radius:50%;background:#10b981;box-shadow:0 0 8px #10b981;animation:pulse 2s infinite}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.5}}
.hstatus-txt{font-size:11px;color:rgba(255,255,255,.6);font-weight:500}

/* LAYOUT */
.wrap{position:relative}
.layout{display:grid;grid-template-columns:390px 1fr;min-height:calc(100vh - 72px);max-width:1700px;margin:0 auto}

/* SIDEBAR */
.sidebar{
  border-right:1px solid var(--bdr);padding:24px 20px;overflow-y:auto;
  background:var(--surf);max-height:calc(100vh - 72px);position:sticky;top:72px;
  scrollbar-width:thin;scrollbar-color:var(--bdr) transparent;
}
.sidebar::-webkit-scrollbar{width:4px}
.sidebar::-webkit-scrollbar-track{background:transparent}
.sidebar::-webkit-scrollbar-thumb{background:var(--bdr-2);border-radius:4px}
.sec-label{
  font-size:10px;font-weight:700;letter-spacing:.1em;text-transform:uppercase;
  color:var(--text-tertiary);margin-bottom:12px;margin-top:22px;
  display:flex;align-items:center;gap:8px
}
.sec-label:first-child{margin-top:0}
.sec-label::after{content:'';flex:1;height:1px;background:var(--bdr)}
.sec-icon{font-size:14px;margin-right:2px}
.igrp{margin-bottom:4px}
.field{margin-bottom:10px}
.field label{display:block;font-size:11.5px;color:var(--text-secondary);margin-bottom:4px;font-weight:600;letter-spacing:.01em}
.field input{
  width:100%;background:var(--surf-alt);border:1.5px solid var(--bdr);border-radius:8px;
  color:var(--text);font-family:var(--mono);font-size:12.5px;padding:8px 11px;outline:none;
  transition:border-color .15s,box-shadow .15s,background .15s;
}
.field input:focus{border-color:var(--primary-light);box-shadow:0 0 0 3px rgba(59,130,246,.12);background:var(--surf);}
.field input:hover:not(:focus){border-color:var(--bdr-2)}
.field .unit{font-size:10px;color:var(--text-tertiary);margin-top:3px;font-family:var(--mono)}
.frow{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.btn{
  width:100%;padding:13px 16px;
  background:linear-gradient(135deg,#7b2ff7 0%,#00c4b4 100%);
  border:none;border-radius:9px;color:#ffffff;
  font-family:var(--sans);font-size:14px;font-weight:700;
  cursor:pointer;letter-spacing:.02em;transition:all .2s;margin-top:20px;
  box-shadow:0 3px 12px rgba(0,196,180,.35),0 1px 3px rgba(123,47,247,.2);
  display:flex;align-items:center;justify-content:center;gap:8px;
}
.btn:hover{transform:translateY(-2px);box-shadow:0 6px 20px rgba(0,196,180,.4),0 2px 6px rgba(123,47,247,.25)}
.btn:active{transform:translateY(0)}
.btn:disabled{opacity:.65;cursor:not-allowed;transform:none}
.btn-icon{font-size:16px}

/* MAIN */
.main{padding:28px 32px;overflow-y:auto;background:var(--bg)}

/* TABS */
.tabs{
  display:flex;gap:2px;margin-bottom:24px;
  background:var(--surf);border:1px solid var(--bdr);
  border-radius:12px;padding:5px;box-shadow:var(--shadow-sm);
}
.tab{
  padding:9px 20px;font-size:12.5px;font-weight:600;letter-spacing:.02em;
  color:var(--text-secondary);cursor:pointer;border-radius:8px;
  transition:all .18s;white-space:nowrap;flex:1;text-align:center;
}
.tab:hover{color:var(--text);background:var(--surf-alt)}
.tab.on{
  color:var(--primary);background:linear-gradient(135deg,rgba(0,196,180,.10),rgba(123,47,247,.05));
  box-shadow:0 1px 4px rgba(26,86,219,.12);border:1px solid rgba(26,86,219,.15);
}
.panel{display:none}.panel.on{display:block}

/* KPI CARDS */
.kgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(175px,1fr));gap:14px;margin-bottom:24px}
.kcard{
  background:var(--surf);border:1px solid var(--bdr);border-radius:12px;
  padding:18px 16px;position:relative;overflow:hidden;
  transition:all .2s;box-shadow:var(--shadow-sm);
}
.kcard:hover{border-color:var(--primary-light);box-shadow:var(--shadow-md);transform:translateY(-2px)}
.kcard::before{content:'';position:absolute;top:0;left:0;right:0;height:3px;background:linear-gradient(90deg,#00c4b4,#7b2ff7,#8a2be2)}
.kcard-icon{position:absolute;top:14px;right:14px;font-size:18px;opacity:.18}
.klbl{font-size:10px;color:var(--text-tertiary);font-family:var(--sans);margin-bottom:8px;letter-spacing:.06em;font-weight:700;text-transform:uppercase}
.kval{font-size:24px;font-weight:800;font-family:var(--mono);color:var(--text);line-height:1}
.kunit{font-size:10px;color:var(--text-secondary);margin-top:5px;font-family:var(--mono);font-weight:500}

/* LOSS CARDS */
.lgrid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:20px}
.lcard{
  background:var(--surf);border:1px solid var(--bdr);border-radius:9px;
  padding:13px 15px;display:flex;justify-content:space-between;align-items:center;
  transition:all .18s;box-shadow:var(--shadow-sm);
}
.lcard:hover{border-color:var(--primary-light);box-shadow:var(--shadow-md)}
.lname{font-size:11px;color:var(--text-secondary);font-family:var(--sans);font-weight:500}
.lval{font-size:13.5px;font-weight:700;font-family:var(--mono);color:var(--primary)}

/* TABLE */
.twrap{overflow-x:auto;border:1px solid var(--bdr);border-radius:12px;background:var(--surf);box-shadow:var(--shadow-sm)}
table{width:100%;border-collapse:collapse;font-size:11.5px;font-family:var(--mono)}
thead th{
  background:linear-gradient(135deg,#1a0050,#00c4b4);
  padding:11px 10px;text-align:right;
  font-weight:700;font-size:9.5px;letter-spacing:.07em;
  color:rgba(255,255,255,.9);white-space:nowrap;
  border-bottom:none;position:sticky;top:0;z-index:2;
}
thead th:first-child{text-align:center}
tbody tr{border-bottom:1px solid var(--bdr);transition:background .1s}
tbody tr:nth-child(even){background:var(--surf-alt)}
tbody tr:hover{background:rgba(26,86,219,.04)}
tbody td{padding:9px 10px;text-align:right;color:var(--text-secondary);font-size:11.5px}
tbody td:first-child{text-align:center;font-weight:700;color:var(--primary);background:rgba(26,86,219,.04);font-size:12px}
.red{color:var(--danger)!important;font-weight:700!important}.grn{color:var(--success)!important;font-weight:600!important}

/* CHARTS */
.charts{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:24px}
.cbox{
  background:var(--surf);border:1px solid var(--bdr);border-radius:12px;
  padding:20px;height:300px;box-shadow:var(--shadow-sm);transition:box-shadow .2s;
}
.cbox:hover{box-shadow:var(--shadow-md)}
.cbox.wide{grid-column:1/-1;height:280px}
.ctitle{
  font-size:10px;font-weight:700;color:var(--text-secondary);
  letter-spacing:.08em;text-transform:uppercase;margin-bottom:14px;
  display:flex;align-items:center;gap:7px;
}
.ctitle::before{content:'';width:3px;height:12px;background:linear-gradient(var(--primary),var(--accent));border-radius:2px}

/* EMPTY */
.empty{text-align:center;padding:80px 40px;color:var(--text-tertiary)}
.empty .ico{font-size:52px;margin-bottom:16px;opacity:.7}
.empty h3{font-size:16px;color:var(--text-secondary);margin-bottom:8px;font-weight:600}
.empty p{font-size:13px;line-height:1.6;color:var(--text-tertiary)}

/* SPINNER & ERROR */
.spin{
  display:inline-block;width:16px;height:16px;
  border:2px solid rgba(255,255,255,.25);border-top-color:#ffffff;
  border-radius:50%;animation:sp .7s linear infinite;
}
@keyframes sp{to{transform:rotate(360deg)}}
.err{
  background:rgba(239,68,68,.06);border:1.5px solid rgba(239,68,68,.25);
  border-radius:9px;padding:14px 16px;font-size:12.5px;color:var(--danger);
  margin-bottom:16px;font-family:var(--mono);word-break:break-all;
  display:flex;align-items:flex-start;gap:10px;
}
.err::before{content:'\26A0';font-size:16px;flex-shrink:0;margin-top:-1px}

/* STEP CARD */
.scard{
  background:var(--surf);border:1px solid var(--bdr);border-radius:12px;
  padding:4px 20px;margin-bottom:16px;box-shadow:var(--shadow-sm);
}
.srow{
  display:flex;justify-content:space-between;align-items:center;
  padding:12px 0;border-bottom:1px solid var(--surf-2);
}
.srow:last-child{border-bottom:none}
.srow-num{
  display:inline-flex;align-items:center;justify-content:center;
  width:22px;height:22px;border-radius:50%;
  background:linear-gradient(135deg,#7b2ff7,#00c4b4);
  color:#fff;font-size:10px;font-weight:800;margin-right:10px;flex-shrink:0;
}
.skey{font-size:12px;color:var(--text-secondary);font-family:var(--sans);font-weight:500;display:flex;align-items:center}
.sval{font-size:14px;font-weight:700;font-family:var(--mono);color:var(--primary)}
.content-sec{
  font-size:10.5px;font-weight:800;letter-spacing:.1em;text-transform:uppercase;
  color:var(--text-tertiary);margin-bottom:12px;margin-top:20px;
  display:flex;align-items:center;gap:8px;
}
.content-sec::after{content:'';flex:1;height:1px;background:var(--bdr)}
.aug-badge{
  display:inline-flex;align-items:center;gap:5px;
  background:linear-gradient(135deg,rgba(249,115,22,.12),rgba(251,146,60,.06));
  border:1px solid rgba(249,115,22,.3);border-radius:6px;padding:3px 9px;
  font-size:10px;font-weight:700;color:var(--accent);letter-spacing:.04em;margin-bottom:16px;
}

/* OPT INFO */
.opt-info{
  display:flex;align-items:flex-start;gap:10px;
  background:linear-gradient(135deg,rgba(249,115,22,.08),rgba(251,146,60,.04));
  border:1px solid rgba(249,115,22,.25);border-radius:9px;padding:12px 14px;margin-bottom:4px;
}
.opt-icon{font-size:22px;flex-shrink:0}
.opt-text{font-size:11.5px;color:var(--text-secondary);line-height:1.55}
.opt-yr-row{
  display:flex;justify-content:space-between;align-items:center;
  padding:7px 0;border-bottom:1px solid var(--surf-2);font-size:12px;
}
.opt-yr-row:last-child{border-bottom:none}
.opt-yr-lbl{color:var(--text-secondary);font-weight:600}
.opt-yr-val{color:var(--accent);font-weight:700;font-family:var(--mono)}

/* DOWNLOAD BTN */
.btn-dl{
  width:100%;padding:11px 16px;margin-top:10px;
  background:linear-gradient(135deg,#065f46,#059669);
  border:none;border-radius:9px;color:#ffffff;
  font-family:var(--sans);font-size:13px;font-weight:700;
  cursor:pointer;letter-spacing:.02em;transition:all .2s;
  box-shadow:0 3px 12px rgba(5,150,105,.3);
  display:flex;align-items:center;justify-content:center;gap:8px;
}
.btn-dl:hover{transform:translateY(-2px);box-shadow:0 6px 20px rgba(5,150,105,.4)}
.btn-dl:active{transform:translateY(0)}
.btn-dl:disabled{opacity:.55;cursor:not-allowed;transform:none}
@media(max-width:1100px){
  .layout{grid-template-columns:1fr}
  .sidebar{position:static;max-height:none;border-right:none;border-bottom:2px solid var(--bdr)}
  .lgrid{grid-template-columns:1fr 1fr}
  .charts{grid-template-columns:1fr}
  .cbox.wide{grid-column:1}
}
@media(max-width:600px){
  .main{padding:16px}
  .kgrid{grid-template-columns:1fr 1fr}
  .lgrid{grid-template-columns:1fr}
  .tabs{flex-wrap:wrap}
}
</style>
</head>
<body>
<div class="wrap">
<header>
  <div class="hdr">
    <div class="logo-wrap">
      <img src="data:image/png;base64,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" alt="Logo" style="width:46px;height:46px;object-fit:contain;">
    </div>
    <div>
      <div class="htitle">BESS Sizing Calculator</div>
      <div class="hsub">Battery Energy Storage System Sizing Tool</div>
    </div>
    <div class="hdr-divider"></div>

    <div class="hstatus">
      <div class="hstatus-dot"></div>
      <span class="hstatus-txt">System Ready</span>
    </div>
  </div>
</header>
<div class="layout">

<!-- Sidebar -->
<aside class="sidebar">
  <div class="igrp">
    <div class="sec-label"><span class="sec-icon">&#9881;</span> System Requirements</div>
    <div class="field"><label>Power at POI (MW)</label><input id="power_poi" type="number" value="165" step="0.1"></div>
    <div class="frow">
      <div class="field"><label>Energy Req. Factor</label><input id="energy_req_pct" type="number" value="0.95" step="0.001"><div class="unit">fraction 0-1</div></div>
      <div class="field"><label>Container Size (MWh)</label><input id="container_size" type="number" value="5.015" step="0.001"></div>
    </div>
    <div class="field"><label>Initial Augmentation Year</label><input id="aug_year" type="number" value="3" min="1" max="10"><div class="unit">years between augmentations</div></div>
  </div>

  <div class="igrp">
    <div class="sec-label"><span class="sec-icon">&#128200;</span> Loss Parameters (Efficiency Factors)</div>
    <div class="field"><label>FAT-SAT Loss Factor</label><input id="fat_sat_loss" type="number" value="1" step="0.0001"><div class="unit">1 = no loss</div></div>
    <div class="field"><label>DOD (Depth of Discharge)</label><input id="dod" type="number" value="1" step="0.001"></div>
    <div class="frow">
      <div class="field"><label>DC Cable Loss</label><input id="dc_cable_loss" type="number" value="0.998" step="0.0001"></div>
      <div class="field"><label>PCS Loss</label><input id="pcs_loss" type="number" value="0.985" step="0.0001"></div>
    </div>
    <div class="frow">
      <div class="field"><label>AC LT Cable Loss</label><input id="ac_lt_cable_loss" type="number" value="0.9969" step="0.0001"></div>
      <div class="field"><label>IDT Combined Loss</label><input id="idt_loss" type="number" value="0.99" step="0.0001"></div>
    </div>
    <div class="frow">
      <div class="field"><label>MV Cable Loss</label><input id="mv_cable_loss" type="number" value="0.9977" step="0.0001"></div>
      <div class="field"><label>Power Transformer</label><input id="pwr_xfmr_loss" type="number" value="0.992" step="0.0001"></div>
    </div>
    <div class="frow">
      <div class="field"><label>Transmission Line</label><input id="tx_line_loss" type="number" value="0.985" step="0.0001"></div>
      <div class="field"><label>Unavailability</label><input id="unavailability" type="number" value="0.985" step="0.0001"></div>
    </div>
    <div class="field"><label>Auxiliary Consumption Loss</label><input id="aux_loss" type="number" value="0.985" step="0.0001"></div>
  </div>

  <div class="igrp">
    <div class="sec-label"><span class="sec-icon">&#128197;</span> Augmentation Config - No. of Containers</div>
    <div class="frow">
      <div class="field"><label>Aug 1</label><input id="aug1_containers" type="number" value="16" min="0"></div>
      <div class="field"><label>Aug 2</label><input id="aug2_containers" type="number" value="16" min="0"></div>
    </div>
    <div class="frow">
      <div class="field"><label>Aug 3</label><input id="aug3_containers" type="number" value="16" min="0"></div>
      <div class="field"><label>Aug 4</label><input id="aug4_containers" type="number" value="16" min="0"></div>
    </div>
    <div class="field"><label>Aug 5</label><input id="aug5_containers" type="number" value="1" min="0"></div>
  </div>

  <div class="igrp">
    <div class="sec-label"><span class="sec-icon">&#128200;</span> Augmentation Year Optimisation</div>
    <div class="opt-info">
      <div class="opt-icon">&#129302;</div>
      <div class="opt-text">Years are <strong>auto-optimised</strong>: each augmentation fires at the first year the dischargeable capacity at PoC falls below the guarantee target.</div>
    </div>
    <div id="opt-years-box" style="display:none">
      <div class="content-sec" style="margin-top:12px">Optimised Schedule</div>
      <div id="opt-years-list"></div>
    </div>
  </div>

  <button class="btn" id="calcBtn" onclick="calculate()">
    <span class="btn-icon">&#9889;</span> Run Calculation
  </button>
  <button class="btn-dl" id="dlBtn" onclick="downloadExcel()" disabled>
    <span>&#128229;</span> Download Excel Report
  </button>
</aside>

<!-- Main -->
<main class="main">
  <div id="errbox" class="err" style="display:none"></div>

  <div class="tabs">
    <div class="tab on"  onclick="tab('summary')">&#128202; Summary</div>
    <div class="tab"     onclick="tab('sizing')">&#128208; Sizing</div>
    <div class="tab"     onclick="tab('aug')">&#128200; Yearly + Augmentation</div>
    <div class="tab"     onclick="tab('noaug')">&#128201; Yearly (No Augmentation)</div>
  </div>

  <!-- Summary -->
  <div id="p-summary" class="panel on">
    <div id="sum-empty" class="empty">
      <div class="ico">&#128267;</div>
      <h3>No Results Yet</h3>
      <p>Configure parameters in the sidebar and click <strong>Run Calculation</strong>.</p>
    </div>
    <div id="sum-content" style="display:none">
      <div class="kgrid" id="sum-kpis"></div>
      <div class="charts">
        <div class="cbox"><div class="ctitle">Dischargeable Capacity at PoC - With Augmentation</div><canvas id="ch-aug"></canvas></div>
        <div class="cbox"><div class="ctitle">Dischargeable Capacity at PoC - No Augmentation</div><canvas id="ch-noaug"></canvas></div>
        <div class="cbox wide"><div class="ctitle">Round Trip Efficiency (%) - With vs Without Augmentation</div><canvas id="ch-rte"></canvas></div>
      </div>
    </div>
  </div>

  <!-- Sizing -->
  <div id="p-sizing" class="panel">
    <div id="siz-empty" class="empty"><div class="ico">&#128208;</div><h3>Not Calculated</h3><p>Run calculation first.</p></div>
    <div id="siz-content" style="display:none">
      <div class="kgrid" id="siz-kpis"></div>
      <div class="content-sec">Loss &amp; Efficiency Breakdown</div>
      <div class="lgrid" id="siz-losses"></div>
      <div class="content-sec" style="margin-top:20px">Sizing Step-by-Step</div>
      <div class="scard" id="siz-steps"></div>
    </div>
  </div>

  <!-- Yearly Aug -->
  <div id="p-aug" class="panel">
    <div id="aug-empty" class="empty"><div class="ico">&#128197;</div><h3>Not Calculated</h3><p>Run calculation first.</p></div>
    <div id="aug-content" style="display:none">
      <div class="aug-badge">&#128295; Includes Augmentation Schedule</div>
      <div class="twrap"><table id="t-aug"></table></div>
    </div>
  </div>

  <!-- Yearly No-Aug -->
  <div id="p-noaug" class="panel">
    <div id="noaug-empty" class="empty"><div class="ico">&#128197;</div><h3>Not Calculated</h3><p>Run calculation first.</p></div>
    <div id="noaug-content" style="display:none">
      <div class="aug-badge" style="border-color:rgba(100,116,139,.3);color:var(--text-secondary);background:rgba(100,116,139,.06)">&#128201; Baseline - No Augmentation</div>
      <div class="twrap"><table id="t-noaug"></table></div>
    </div>
  </div>

</main>
</div>
</div>

<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
<script>
const TABS = ['summary','sizing','aug','noaug'];
const charts = {};

function tab(name) {
  document.querySelectorAll('.tab').forEach((t,i) => t.classList.toggle('on', TABS[i] === name));
  TABS.forEach(n => document.getElementById('p-'+n).classList.toggle('on', n === name));
}

function v(id) { return document.getElementById(id).value; }

async function calculate() {
  const btn = document.getElementById('calcBtn');
  btn.innerHTML = '<span class="spin"></span>&nbsp;Calculating...';
  btn.disabled = true;
  document.getElementById('errbox').style.display = 'none';

  const payload = {
    power_poi: v('power_poi'), energy_req_pct: v('energy_req_pct'),
    container_size: v('container_size'), aug_year: 3,
    fat_sat_loss: v('fat_sat_loss'), dod: v('dod'),
    dc_cable_loss: v('dc_cable_loss'), pcs_loss: v('pcs_loss'),
    ac_lt_cable_loss: v('ac_lt_cable_loss'), idt_loss: v('idt_loss'),
    mv_cable_loss: v('mv_cable_loss'), pwr_xfmr_loss: v('pwr_xfmr_loss'),
    tx_line_loss: v('tx_line_loss'), unavailability: v('unavailability'),
    aux_loss: v('aux_loss'),
    aug1_containers: v('aug1_containers'), aug2_containers: v('aug2_containers'),
    aug3_containers: v('aug3_containers'), aug4_containers: v('aug4_containers'),
    aug5_containers: v('aug5_containers'),
  };

  // Store payload globally for Excel export
  window._lastPayload = payload;

  try {
    const resp = await fetch('/calculate', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(payload)
    });
    const text = await resp.text();
    let data;
    try { data = JSON.parse(text); }
    catch(e) { throw new Error('Server error: ' + text.slice(0,400)); }
    if (!data.success) throw new Error(data.error || 'Unknown error');
    render(data);
    document.getElementById('dlBtn').disabled = false;
  } catch(e) {
    document.getElementById('errbox').textContent = e.message;
    document.getElementById('errbox').style.display = 'flex';
  } finally {
    btn.innerHTML = '<span class="btn-icon">&#9889;</span> Run Calculation';
    btn.disabled = false;
  }
}

async function downloadExcel() {
  const btn = document.getElementById('dlBtn');
  btn.innerHTML = '<span class="spin"></span>&nbsp;Generating...';
  btn.disabled = true;
  try {
    const resp = await fetch('/export', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(window._lastPayload || {})
    });
    if (!resp.ok) {
      const t = await resp.text();
      throw new Error('Export failed: ' + t.slice(0,300));
    }
    const blob = await resp.blob();
    const url  = URL.createObjectURL(blob);
    const a    = document.createElement('a');
    a.href     = url;
    a.download = 'BESS_Simulation_Results.xlsx';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  } catch(e) {
    alert('Download error: ' + e.message);
  } finally {
    btn.innerHTML = '<span>&#128229;</span> Download Excel Report';
    btn.disabled = false;
  }
}

function kcard(lbl, val, unit, col, icon) {
  return `<div class="kcard"><div class="kcard-icon">${icon||''}</div><div class="klbl">${lbl}</div><div class="kval" style="color:${col||'var(--text)'}">${val}</div><div class="kunit">${unit}</div></div>`;
}

function render(d) {
  const {sizing: s, summary: sm, yearly_aug: ya, yearly_no: yn, opt_aug_years: optYrs} = d;

  // Show optimised augmentation schedule in sidebar
  if (optYrs) {
    const labels = ['Aug 1','Aug 2','Aug 3','Aug 4','Aug 5'];
    const containers = [
      parseInt(v('aug1_containers')||0), parseInt(v('aug2_containers')||0),
      parseInt(v('aug3_containers')||0), parseInt(v('aug4_containers')||0),
      parseInt(v('aug5_containers')||0)
    ];
    const active = optYrs.map((yr, i) => ({yr, nc: containers[i], lbl: labels[i]}))
                         .filter(x => x.nc > 0);
    if (active.length > 0) {
      document.getElementById('opt-years-box').style.display = 'block';
      document.getElementById('opt-years-list').innerHTML = active.map(x =>
        `<div class="opt-yr-row">
           <span class="opt-yr-lbl">${x.lbl} &nbsp;(${x.nc} containers)</span>
           <span class="opt-yr-val">Year ${x.yr}</span>
         </div>`
      ).join('');
    }
  }

  document.getElementById('sum-empty').style.display = 'none';
  document.getElementById('sum-content').style.display = 'block';
  document.getElementById('sum-kpis').innerHTML = [
    kcard('Container Size',      s.container_size.toFixed(3),  'MWh',       '#1a56db','&#128267;'),
    kcard('Total Containers',    s.total_containers,            'units',     '#1a56db','&#128230;'),
    kcard('Initial DC Capacity', s.initial_capacity.toFixed(2),'MWh',       'var(--text)','&#9889;'),
    kcard('Energy at PoC',       s.energy_cap_poc.toFixed(2),  'MWh req.',  'var(--text)','&#127919;'),
    kcard('Round Trip Eff.',     s.rte_pct.toFixed(2)+'%',     'at POI',    '#10b981','&#128260;'),
    kcard('Max DOD',             (parseFloat(v('dod'))*100).toFixed(1)+'%','depth','#f59e0b','&#128202;'),
    kcard('Charge Efficiency',   s.charge_eff_pct.toFixed(2)+'%','',        'var(--text-secondary)','&#8593;'),
    kcard('Discharge Efficiency',s.discharge_eff_pct.toFixed(2)+'%','',     'var(--text-secondary)','&#8595;'),
  ].join('');

  mkChart('ch-aug',   ya, 'Dischargeable at PoC');
  mkChart('ch-noaug', yn, 'Dischargeable at PoC');
  mkRteChart(ya, yn);

  document.getElementById('siz-empty').style.display = 'none';
  document.getElementById('siz-content').style.display = 'block';
  document.getElementById('siz-kpis').innerHTML = [
    kcard('Energy at PoC',       s.energy_cap_poc.toFixed(3),  'MWh',  '#1a56db','&#127919;'),
    kcard('Final Energy (DC)',    s.final_energy_dc.toFixed(3), 'MWh',  'var(--text)','&#9889;'),
    kcard('Total Containers',    s.total_containers,            'Nos',  '#1a56db','&#128230;'),
    kcard('Initial Capacity',    s.initial_capacity.toFixed(3), 'MWh',  'var(--text)','&#128267;'),
    kcard('RTE at POI',          s.rte_pct.toFixed(3)+'%',     '',     '#10b981','&#128260;'),
    kcard('Charging Eff.',       s.charge_eff_pct.toFixed(3)+'%','',   'var(--text-secondary)','&#8593;'),
    kcard('Discharging Eff.',    s.discharge_eff_pct.toFixed(3)+'%','', 'var(--text-secondary)','&#8595;'),
    kcard('Spare Containers',    s.spare_containers,            'reserve','#f59e0b','&#128737;'),
  ].join('');

  document.getElementById('siz-losses').innerHTML = [
    ['Combined AC Losses (E18)', ((1-s.e18)*100).toFixed(3)+'%'],
    ['DOD Uncertainty Loss',     (s.dod_uncertainty*100).toFixed(2)+'%'],
    ['DOD Factor',               s.dod_factor.toFixed(4)],
    ['FAT-SAT Loss',             (s.fat_sat_loss*100).toFixed(2)+'%'],
    ['FAT-SAT Factor',           s.fat_sat_factor.toFixed(4)],
    ['Sizing Factor (Electrical)',s.sizing_factor.toFixed(6)],
  ].map(([n,val]) => `<div class="lcard"><span class="lname">${n}</span><span class="lval">${val}</span></div>`).join('');

  document.getElementById('siz-steps').innerHTML = [
    ['Requirement of Energy at PoC',                  s.energy_cap_poc.toFixed(4)+' MWh'],
    ['Sizing Factor (SOH x AC losses x dis.grp.eff)', s.sizing_factor.toFixed(6)],
    ['Energy Required at DC Side',                    s.energy_dc_side.toFixed(4)+' MWh'],
    ['DOD Uncertainty Loss',                          (s.dod_uncertainty*100).toFixed(2)+'%'],
    ['DOD Factor',                                    s.dod_factor.toFixed(4)],
    ['FAT-SAT Degradation Loss',                      (s.fat_sat_loss*100).toFixed(2)+'%'],
    ['FAT-SAT Sizing Factor',                         s.fat_sat_factor.toFixed(4)],
    ['Final DC Storage Required',                     s.final_energy_dc.toFixed(4)+' MWh'],
    ['Single Container Size',                         s.container_size.toFixed(4)+' MWh'],
    ['Containers Required (ROUNDUP)',                 s.total_containers+' Nos'],
    ['Initial BESS Capacity',                         s.initial_capacity.toFixed(4)+' MWh'],
    ['Round Trip Efficiency (POI)',                   s.rte_pct.toFixed(3)+'%'],
    ['Charging Efficiency',                           s.charge_eff_pct.toFixed(3)+'%'],
    ['Discharging Efficiency',                        s.discharge_eff_pct.toFixed(3)+'%'],
  ].map(([k,val],i) => `<div class="srow"><span class="skey"><span class="srow-num">${i+1}</span>${k}</span><span class="sval">${val}</span></div>`).join('');

  mkTable('t-aug',   ya);
  mkTable('t-noaug', yn);
  ['aug','noaug'].forEach(id => {
    document.getElementById(id+'-empty').style.display = 'none';
    document.getElementById(id+'-content').style.display = 'block';
  });
}

const COLS = [
  {k:'year',             h:'Year'},
  {k:'year_end',         h:'Yr End'},
  {k:'bess_sizing',      h:'BESS Sizing (MWh)'},
  {k:'soh_pct',          h:'SOH (%)'},
  {k:'container_eff_pct',h:'Container Eff (%)'},
  {k:'eff_soh',          h:'Eff. SOH'},
  {k:'chg_grp_eff',      h:'Chg Grp Eff'},
  {k:'dis_grp_eff',      h:'Dis Grp Eff'},
  {k:'dc_degraded',      h:'DC Degraded (MWh)'},
  {k:'usable_capacity',  h:'Usable Cap (MWh)'},
  {k:'charge_eff',       h:'Chg Eff'},
  {k:'discharge_eff',    h:'Dis Eff'},
  {k:'chargeable_poc',   h:'Chargeable PoC (MWh)'},
  {k:'dischargeable_poc',h:'Dischargeable PoC (MWh)'},
  {k:'dischargeable_nua',h:'Dis. w/o UA (MWh)'},
  {k:'rte_pct',          h:'RTE (%)'},
  {k:'guarantee_mwh',    h:'Guarantee (MWh)'},
];

function mkTable(id, rows) {
  const th = `<thead><tr>${COLS.map(c=>`<th>${c.h}</th>`).join('')}</tr></thead>`;
  const tb = `<tbody>${rows.map(r => {
    const cls = r.dischargeable_poc < r.guarantee_mwh ? 'red' : 'grn';
    return `<tr>${COLS.map(c => {
      let val = r[c.k];
      if (typeof val === 'number') val = val.toFixed(3);
      const cl = c.k === 'dischargeable_poc' ? cls : '';
      return `<td class="${cl}">${val}</td>`;
    }).join('')}</tr>`;
  }).join('')}</tbody>`;
  document.getElementById(id).innerHTML = th + tb;
}

function destroyChart(id) { if(charts[id]){charts[id].destroy();delete charts[id];} }

const CHART_DEFAULTS = {
  responsive:true, maintainAspectRatio:false,
  plugins:{legend:{labels:{color:'#64748b',font:{size:11,family:"'Inter',sans-serif"}}}},
  scales:{
    x:{ticks:{color:'#94a3b8',font:{size:9}},grid:{color:'rgba(226,232,240,.6)'}},
    y:{ticks:{color:'#94a3b8',font:{size:9}},grid:{color:'rgba(226,232,240,.6)'}}
  }
};

function mkChart(cid, rows, label) {
  destroyChart(cid);
  const ctx = document.getElementById(cid).getContext('2d');
  charts[cid] = new Chart(ctx, {
    type:'line',
    data:{
      labels: rows.map(r=>'Y'+r.year),
      datasets:[
        {label:'Dischargeable at PoC', data:rows.map(r=>r.dischargeable_poc),
         borderColor:'#1a56db', backgroundColor:'rgba(26,86,219,.07)', tension:.3, fill:true, pointRadius:3, pointBackgroundColor:'#1a56db', borderWidth:2},
        {label:'Guarantee', data:rows.map(r=>r.guarantee_mwh),
         borderColor:'#f97316', borderDash:[5,4], tension:.1, fill:false, pointRadius:0, borderWidth:2},
      ]
    },
    options: CHART_DEFAULTS
  });
}

function mkRteChart(ya, yn) {
  destroyChart('ch-rte');
  const ctx = document.getElementById('ch-rte').getContext('2d');
  const opts = JSON.parse(JSON.stringify(CHART_DEFAULTS));
  opts.scales.y.ticks.callback = v => v+'%';
  charts['ch-rte'] = new Chart(ctx, {
    type:'line',
    data:{
      labels: ya.map(r=>'Y'+r.year),
      datasets:[
        {label:'With Augmentation',    data:ya.map(r=>r.rte_pct),
         borderColor:'#1a56db', backgroundColor:'rgba(26,86,219,.07)', tension:.3, fill:true, pointRadius:3, pointBackgroundColor:'#1a56db', borderWidth:2},
        {label:'Without Augmentation', data:yn.map(r=>r.rte_pct),
         borderColor:'#f97316', borderDash:[4,3], tension:.3, fill:false, pointRadius:3, pointBackgroundColor:'#f97316', borderWidth:2},
      ]
    },
    options: opts
  });
}

document.addEventListener('DOMContentLoaded', () => calculate());
</script>
</body>
</html>"""


if __name__ == '__main__':
    print("\n  ⚡ BESS Sizing Calculator")
    print("  → Open http://localhost:5050 in your browser\n")
    app.run(debug=False, port=5050)
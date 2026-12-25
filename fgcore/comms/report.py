"""The Link Budget window's text: one receiver's LinkResult written out
term by term, hop by hop, as plain text (spec section 3.5). Pure: the
window shows it and its Copy button puts the same text on the
clipboard. C3b (spec 4.5) adds each hop's jamming J/N, interference
I/N, C/(N0 + J0 + I0) and the jammers above the noise ("Jammed by"),
the end-to-end C/(N + J + I) and the margin without jamming and
interference. Plain Python, no Qt."""

from fgcore.comms.link_budget import BOLTZMANN_DBM_PER_K_HZ
from fgcore.comms.links import HopResult, LinkResult
from fgcore.units import fmt


def format_ber(value: float | None) -> str:
    """A BER for display: scientific with one decimal ("3.2e-09"),
    "< 1e-15" below that, "--" for None."""
    if value is None:
        return "--"
    if value < 1e-15:
        return "< 1e-15"
    return f"{value:.1e}"


def status_text(result: LinkResult | None) -> str:
    """The Link column text: "Up", "Marginal", "Down", or
    "Down: <reason>" when a reason decided it; "--" for no result."""
    if result is None:
        return "--"
    return result.status if not result.reason else f"{result.status}: {result.reason}"


def _row(label: str, value: str) -> str:
    """One aligned "label   value" line."""
    return f"  {label:<34}{value}"


def _hop_lines(hop: HopResult, label_for) -> list[str]:
    """The budget lines of one hop. A hop with jamming or interference
    also gets J/N, I/N, C/(N0 + J0 + I0) and one "Jammed by" line per
    jammer whose J/N alone is above 0 dB (label_for(None, jammer id))."""
    lines = [
        f"{label_for(hop.transmitter_owner, hop.transmitter_id)} -> {label_for(hop.receiver_owner, hop.receiver_id)}",
        _row("Range", fmt(hop.range_km, "distance", "km")),
        _row("Frequency", f"{hop.frequency_mhz:.3f} MHz"),
    ]
    if hop.power_dbm is not None:
        lines.append(_row("Transmit power", f"{hop.power_dbm:.2f} dBm"))
    if hop.tx_line_loss_db is not None:
        lines.append(_row("Transmit line loss", f"{hop.tx_line_loss_db:.2f} dB"))
    if hop.tx_gain_dbi is not None:
        lines.append(_row("Transmit antenna gain", f"{hop.tx_gain_dbi:.2f} dBi"))
    lines += [
        _row("EIRP", f"{hop.eirp_dbm:.2f} dBm"),
        _row("Free-space path loss", f"{hop.fspl_db:.2f} dB"),
        # Group C lines, only when that effect is in the budget.
        *([_row("Polarization loss", f"{hop.pol_loss_db:.2f} dB")] if hop.pol_loss_db else []),
        *([_row("Extra gains and losses", f"{hop.extra_db:+.2f} dB")] if hop.extra_db else []),
        *([_row("Rain loss", f"{hop.rain_db:.2f} dB")] if hop.rain_db else []),
        _row("Received isotropic power", f"{hop.rip_dbm:.2f} dBm"),
    ]
    if hop.rx_gain_dbi is not None:
        lines.append(_row("Receive antenna gain", f"{hop.rx_gain_dbi:.2f} dBi"))
    if hop.carrier_dbm is not None:
        lines.append(_row("Carrier power C", f"{hop.carrier_dbm:.2f} dBm"))
    if hop.rx_line_loss_db is not None:
        lines.append(_row("Receive line loss", f"{hop.rx_line_loss_db:.2f} dB"))
    if hop.antenna_temp_k is not None:
        lines.append(_row("Antenna temperature", f"{hop.antenna_temp_k:.1f} K"))
    if hop.noise_figure_db is not None:
        lines.append(_row("Noise figure", f"{hop.noise_figure_db:.2f} dB"))
    if hop.tsys_k is not None:
        lines.append(_row("System temperature", f"{hop.tsys_k:.1f} K"))
    lines += [
        _row("G/T", f"{hop.gt_dbk:.2f} dB/K"),
        _row("Boltzmann's constant", f"{BOLTZMANN_DBM_PER_K_HZ:.1f} dBm/K/Hz"),
        _row("C/N0", f"{hop.cn0_dbhz:.2f} dB-Hz"),
    ]
    if hop.jn_db is not None:
        lines.append(_row("Jamming J/N", f"{hop.jn_db:.2f} dB"))
    if hop.in_db is not None:
        lines.append(_row("Interference I/N", f"{hop.in_db:.2f} dB"))
    if hop.jn_db is not None or hop.in_db is not None:
        lines.append(_row("C/(N0+J0+I0)", f"{hop.effective_cn0_dbhz:.2f} dB-Hz"))
    lines += [_row("Jammed by", label_for(None, jammer_id)) for jammer_id in hop.jammed_by]
    lines.append(_row("Line of sight", "clear" if hop.visible else "blocked by terrain"))
    return lines


def link_budget_text(title: str, result: LinkResult | None, label_for) -> str:
    """The whole report. title: the first line ("Receiver 1 on F1").
    label_for(owner_key, attachment_id) -> "Owner / Name" names each end
    (and each jammer, with owner_key None: label_for names it by its own
    owner).
    With no result (no SUT telemetry yet) it says so; with no hops it
    gives the status and reason only."""
    lines = [title, ""]
    if result is None:
        lines.append("No link data yet: link budgets are worked out while FlightGear is connected.")
        return "\n".join(lines)
    lines.append(_row("Status", status_text(result)))
    for number, hop in enumerate(result.hops, start=1):
        hop_lines = _hop_lines(hop, label_for)
        lines += ["", f"Hop {number} of {len(result.hops)}: {hop_lines[0]}", *hop_lines[1:]]
    if result.ebno_db is None:
        return "\n".join(lines)
    # With several hops the modulation, coding gain, Eb/N0, required Eb/N0
    # and margin are those of the worst segment of the chain (the stretch
    # between regenerative relays with the least margin), so say so.
    multi = len(result.hops) > 1
    worst = " (worst segment)" if multi else ""
    jammed = any(hop.jn_db is not None or hop.in_db is not None for hop in result.hops)
    lines += [
        "",
        "End to end" if multi else "Link",
        _row(f"Modulation{worst}", result.modulation),
        _row("Data rate", f"{result.data_rate_bps / 1000.0:g} kbit/s"),
        _row(f"Eb/N0{worst}", f"{result.ebno_db:.2f} dB"),
        _row(f"Coding gain{worst}", f"{result.coding_gain_db:.2f} dB"),
        _row(f"Required Eb/N0{worst}", f"{result.required_ebno_db:.2f} dB"),
        _row("Target BER", format_ber(result.target_ber)),
        _row(f"Margin{worst}", f"{result.margin_db:.2f} dB"),
    ]
    if jammed and result.margin_clear_db is not None:
        lines.append(_row(f"Margin without J and I{worst}", f"{result.margin_clear_db:.2f} dB"))
    lines += [
        _row("BER", format_ber(result.ber)),
        _row("Bandwidth", f"{result.bandwidth_hz / 1e6:.4f} MHz"),
        _row("C/(N+J+I)" if jammed else "C/N", f"{result.cn_db:.2f} dB"),
        _row("Received power", f"{result.received_dbm:.2f} dBm"),
    ]
    return "\n".join(lines)

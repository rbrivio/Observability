from astroplan import Observer, FixedTarget, AltitudeConstraint, AtNightConstraint, MoonSeparationConstraint
from astroplan.plots import plot_altitude
from astroplan.utils import time_grid_from_range
from astropy.time import Time
from astropy.coordinates import SkyCoord, get_sun, get_moon, EarthLocation
import astropy.units as u
from datetime import timedelta
import numpy as np
import matplotlib.dates as mdates
import matplotlib.cm as cm
from matplotlib.axes import Axes

observatories = {'La Silla': 'lasilla', 'Paranal': 'paranal', 'La Palma': 'lapalma', 'Mt. Graham': 'lbt', 'Mauna Kea': 'Gemini North', 'Cerro Pachon': 'Gemini South', 'Cerro Tololo':'lco', 'Xinglong':'Beijing XingLong Observatory', 'MeerKAT':'MeerKAT', 'Asiago':'Mt. Ekar 182 cm Telescope', 'San Pedro Martir':'Observatorio Astronomico Nacional, San Pedro Martir'}
custom_sites = {'LBT': Observer(
            location=EarthLocation(
            lat=32.7013*u.deg,
            lon=-109.8891*u.deg,
            height=3191*u.m),
            name='LBT',
            timezone='US/Arizona'),
        'Gemini-North': Observer(
            location=EarthLocation(
            lat=19.8238*u.deg,
            lon=-155.4691*u.deg,
            height=4213*u.m),
            name='Gemini North',
            timezone='US/Hawaii'),
        'Xinglong': Observer(
            location=EarthLocation(
            lat=40.3958*u.deg,
            lon=117.5775*u.deg,
            height=900*u.m),
            name='Xinglong',
            timezone='Asia/Shanghai'),
            }


if not hasattr(Axes, "plot_date"):
    def _plot_date(self, x, y, fmt="o", tz=None, xdate=True, ydate=False, **kwargs):
        if xdate:
            self.xaxis_date(tz)
        if ydate:
            self.yaxis_date(tz)
        return self.plot(x, y, fmt, **kwargs)

    Axes.plot_date = _plot_date

def safe_time(t):
    return None if t.mask else t

def coords_conv(ra_input, dec_input):
    if isinstance(ra_input, str) and str(ra_input).find(':') != -1:
        coord = SkyCoord(ra=ra_input, dec=dec_input, frame='icrs', unit=(u.hourangle, u.deg))
        return coord, coord.ra.deg, coord.dec.deg
    elif str(ra_input).find(':') == -1:
        coord = SkyCoord(ra=ra_input, dec=dec_input, frame='icrs', unit=(u.deg, u.deg))
        ra_str, dec_str = coord.to_string('hmsdms', sep=':', precision=2).split()
        return coord, ra_str, dec_str

def get_evening_morning(telescope):
    now = Time.now()
    morning = telescope.twilight_morning_astronomical(now).iso
    evening = telescope.twilight_evening_astronomical(now, which = 'next').iso
    if morning<now<evening:
        morning = telescope.twilight_morning_astronomical(now, which = 'next').iso
    else:
        evening = telescope.twilight_evening_astronomical(now).iso

    return Time(evening), Time(morning)

def airmass(elev_deg):
    elev_deg = np.clip(elev_deg, 0.1, 90)
    return 1 / (np.sin(np.radians(elev_deg)) + 0.50572 * (elev_deg + 6.07995)**-1.6364)

def constraint_array(constraints, observer, targets, times=None, time_range=None, time_grid_resolution=300*u.second): # time grid defined to be 5 min
    """
    Function to compute the constraint array based on observational constraints like airmass, moon separation, etc.
    observer: the telescope observer location, targets: the targets to be observed, times: the times at which the constraints are evaluated
    time_range: the range of times to consider for the constraints, time_grid_resolution: the time steps between observations, defaul 5minutes
    """

    # Adjust time_range if it is a scalar
    if hasattr(time_range, 'isscalar') and time_range.isscalar:
        time_range = (time_range-12*u.hour, time_range+12*u.hour) # 24h window centered around time_range +/- 12 h

    # Apply all constraints to observer and targets, to create boolean arrays
    applied_constraints = [constraint(observer, targets, times=times, time_range=time_range,
                                      time_grid_resolution=time_grid_resolution, grid_times_targets=True)
                           for constraint in constraints]

    # Combine all constraints in a single boolean array using logical AND operation
    constraint_arr = np.logical_and.reduce(applied_constraints)

    # If times are not provided, generate a time grid based on the given range
    if times is None and time_range is not None:
        times = time_grid_from_range(time_range, time_resolution=time_grid_resolution)

    obs_array = [1 if constraint_arr[0][index] else 0 for index in range(len(constraint_arr[0]))]

    return np.array(obs_array, dtype=bool)

def do_plot(ax,xlbl="",ylbl="",title="",ylbl_right="",linwidth=2,tickxfonsiz=15,tickyfonsiz=15,xlblfonsiz=20,ylblfonsiz=20,titlefonsiz=25,titlepad=20,right=False,top=False):
    # Lines
    [i.set_linewidth(linwidth) for i in ax.spines.values()]
    # Ticks
    ax.tick_params(axis='both', which='major', direction='in', top=top, right=right, labelsize='xx-large',width=1,length=8)
    ax.tick_params(axis='both', which='minor', direction='in', top=top, right=right, labelsize='x-large',width=1,length=5,pad=8)
    #
    for tickx,ticky in zip(ax.xaxis.get_major_ticks(),ax.yaxis.get_major_ticks()):
        tickx.label1.set_fontsize(tickxfonsiz) 
        ticky.label1.set_fontsize(tickyfonsiz)
    ax.set_title(title,fontsize=titlefonsiz,pad=titlepad)

def plot_source(ax, ra_input,dec_input, observer, times, moon_altaz, target_name, color, constraints=None):

    # Prepare quantities for plot
    target_coord,_,_ = coords_conv(ra_input, dec_input)
    target = FixedTarget(name=target_name, coord=target_coord)

    altaz = observer.altaz(times, target)
    altitudes = altaz.alt
    moon_distance = altaz.separation(moon_altaz).deg

    plot_altitude(target, observer, times, ax=ax, style_kwargs={'color':color,'linewidth':3,'linestyle':'-','marker':''})

    line = ax.get_lines()[-1]
    line.set_picker(5)
    line.set_zorder(10)
    line.set_gid(target_name)
    artists = [line]

    if constraints:
        cons_arr = constraint_array(constraints, observer, [target], times=times)
        # Dim the base line, so the observable part stands out
        line.set_alpha(0.35)

        alt_deg = altitudes.to_value(u.deg)
        overlay, = ax.plot(times.datetime, np.where(cons_arr, alt_deg, np.nan), color=color, linewidth=5, linestyle='-', zorder=11, solid_capstyle='butt')
        overlay.set_gid(target_name)
        overlay.set_picker(5)
        artists.append(overlay)

        d = np.diff(cons_arr.astype(int))
        idx = np.flatnonzero(d)
        edges = idx + (d[idx] == 1)
        for i in edges:
            mk, = ax.plot(times[i].datetime, alt_deg[i], marker='|', color='k', ms=14, mew=2, zorder=12)
            mk.set_gid(target_name)
            artists.append(mk)

    moon_anns = []
    for t,md,alt in zip(times[::25],moon_distance[::25],altitudes[::25]):
        ann = ax.annotate(f"{md:.1f}°", (t.datetime, alt.to_value(u.deg)), textcoords="offset points", xytext=(0,15), ha="center", fontsize=10, c=color)
        moon_anns.append(ann)
    #ax.annotate(f"{target_name}", (times[0].datetime,altitudes[0].to_value(u.deg)), textcoords="offset points", xytext=(0,15), ha="center", fontsize=10, c='green')
    artists.extend(moon_anns)

    return artists

def plot_observability(ax, site, ra_input, dec_input, target_names=[], date='today', constraints=None):
    
    if not site in ('La Silla', 'Paranal', 'La Palma', 'Mt. Graham', 'Asiago', 'Mauna Kea', 'Cerro Pachon', 'Cerro Tololo', 'Xinglong', 'MeerKAT', 'San Pedro Martir'):
        raise ValueError("Invalid site provided. Admitted values: 'LaSilla', 'Paranal', 'LaPalma', 'Mt. Graham', 'Asiago', 'Cerro Tololo', 'Mauna Kea', 'Cerro Pachon', 'Xinglong', 'MeerKAT', 'San Pedro Martir'")

    if site in custom_sites:
        observer = custom_sites[site]
    else:
        observer = Observer.at_site(observatories[site])
    
    colors = cm.tab10(np.linspace(0, 1, len(ra_input)))

    do_plot(ax,f'Time [UTC]','Altitude [deg]',f'Visibility on {date} (UTC) at {site}',titlefonsiz=22)

    if date in (None, '', 'today'):
        date = Time.now().to_value('iso', subfmt='date')

    # Approximate local solar noon (UTC) of the chosen date at this site
    lon_h = observer.location.lon.deg / 15.0
    start_time = Time(date) + (12 - lon_h) * u.hour
    times = start_time + np.linspace(0, 24, 300) * u.hour

    # Compute exact twilight times
    sunset = observer.sun_set_time(start_time, which='next')
    sunrise = observer.sun_rise_time(sunset, which='next')
    civil_twilight_start = observer.twilight_evening_civil(sunset, which='nearest')
    civil_twilight_end = observer.twilight_morning_civil(sunrise, which='nearest')
    
    # Get moon distance
    moon_coords = get_moon(times, observer.location)
    moon_target = FixedTarget(name='Moon', coord=moon_coords)
    moon_altaz = observer.altaz(times, get_moon(times, observer.location))

    ax_right = ax.twinx()
    ax_right.set_zorder(0)
    ax.set_zorder(1)
    ax.patch.set_visible(False)
    ax_right.set_yticks(np.arange(10, 100, 10))
    ax_right.set_yticklabels([f"{airmass(alt):.2f}" for alt in np.arange(10, 100, 10)])
    ax_right.set_ylabel('Airmass', fontsize=20)
    ax_right.tick_params(axis='both', which='major', direction='in', labelsize='xx-large',width=1,length=8)
    ax_right.tick_params(axis='both', which='minor', direction='in', labelsize='x-large',width=1,length=5,pad=8)
    for ticky_r in ax_right.yaxis.get_major_ticks():
        ticky_r.label1.set_fontsize(15)

    ax.axhline(30, color='gray', linestyle=':', alpha=0.6)
    ax.axhline(20, color='gray', linestyle='--', alpha=0.4)

    # Add vertical lines for sunset and sunrise
    for time, color, label in zip([sunset, sunrise], ['orangered','orange'], ['Sunset', 'Sunrise']):
        x = time.datetime
        tr = ax.get_xaxis_transform() 
        ax.plot([x], [1.0], marker='v', ms=11, color=color, mec='white', mew=1, transform=tr,clip_on=False, zorder=20)
        ax.plot([x], [0.01], marker='^', ms=11, color=color, mec='white', mew=1, transform=tr,clip_on=False, zorder=20)
        ax.annotate(f"{time.ymdhms[3]:02d}:{time.ymdhms[4]:02d}", (time.datetime+timedelta(minutes=6),74), ha="center", 
fontsize='medium', c=color, rotation=90)
        ax.annotate(label, (time.datetime+timedelta(minutes=6),1.02), va="bottom", xycoords=("data", "axes fraction"), 
ha="center", fontsize='medium', c=color, rotation=0)
        #ax.fill_between(time.datetime, 0, 90, color='#ffd27f', alpha=0.25, lw=0, zorder=0)

    # Ensure evening and morning are ok
    astro_start = safe_time(observer.twilight_evening_astronomical(sunset, which='nearest'))
    astro_end = safe_time(observer.twilight_morning_astronomical(sunrise, which='nearest'))
    civil_start = safe_time(observer.twilight_evening_civil(sunset, which='nearest'))
    civil_end = safe_time(observer.twilight_morning_civil(sunrise, which='nearest'))

    if astro_start and astro_end:
        ax.axvspan(astro_start.datetime,astro_end.datetime,
            color='navy', alpha=0.1) #, label='Astronomical twilight')
        ax.annotate(f"{astro_start.ymdhms[3]:02d}:{astro_start.ymdhms[4]:02d}",(astro_start.datetime - timedelta(minutes=12), 75),
                    ha="center", fontsize='medium', color='blue', rotation=90)
        ax.annotate(f"{astro_end.ymdhms[3]:02d}:{astro_end.ymdhms[4]:02d}",(astro_end.datetime + timedelta(minutes=12), 75),
                    ha="center", fontsize='medium', color='blue', rotation=90)
    if civil_start and civil_end:
        ax.axvspan(civil_start.datetime,civil_end.datetime,
            color='lightblue', alpha=0.3) #, label='Civil twilight')

    # Plot altitude vs. time
    moon_degs = {}
    for ra,dec,target_name,color in zip(ra_input,dec_input,target_names,colors):
        annotations = plot_source(ax, ra,dec, observer, times, moon_altaz, target_name,color, constraints=constraints)
        moon_degs[target_name] = annotations

    plot_altitude(moon_target, observer, times, ax=ax, style_kwargs={'color':'blue','linewidth':1.5,'linestyle':'--','marker':''})

    ax.set_xlabel('Time [UTC]', fontsize=20)
    ax.set_ylabel('Altitude [deg]', fontsize=20)
    ax_right.set_ylim(0, 90)

    handles, labels = ax.get_legend_handles_labels()
    by_label = dict(zip(labels, handles))
    ax.legend(by_label.values(), by_label.keys(), ncol=2, fontsize='medium', loc='lower right', framealpha=1, edgecolor='black')

    ax.xaxis.set_major_locator(mdates.HourLocator(interval=2))
    ax.xaxis.set_minor_locator(mdates.HourLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M'))

    ax.set_xlim(civil_twilight_start.datetime - timedelta(hours=2), civil_twilight_end.datetime + timedelta(hours=2))
    ax.set_ylim(0,90)
    
    ax.figure.tight_layout()

    return moon_degs

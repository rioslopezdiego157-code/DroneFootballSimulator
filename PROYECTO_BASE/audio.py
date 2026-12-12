"""Audio del estadio y del dron, sintetizado sin recursos externos."""

from array import array
from io import BytesIO
from math import exp, pi, sin, tau
from random import Random
import sys
import wave

from panda3d.core import Filename, VirtualFileMountRamdisk, VirtualFileSystem
from ursina import application


SAMPLE_RATE = 22050


def _synthesize(name, duration):
    """Genera PCM mono de 16 bits. Cada sonido usa su propia semilla."""
    rng = Random(5)
    pcm = array('h')
    noise = 0.0
    count = round(duration * SAMPLE_RATE)
    for index in range(count):
        t = index / SAMPLE_RATE
        white = rng.uniform(-1, 1)
        noise += .12 * (white - noise)
        if name == 'crowd':
            swell = .55 + .16 * sin(tau * .5 * t) + .12 * sin(tau * 1.25 * t)
            edge = min(1, t / .04, (duration - t) / .04)
            sample = (1.6 * noise + .18 * white) * swell * edge
        elif name == 'rotor':
            phase = tau * 110 * t + .23 * sin(tau * 14 * t)
            sample = (.37 * sin(phase) + .19 * sin(2 * phase) + .09 * sin(4 * phase))
            sample *= .8 + .2 * sin(tau * 28 * t)
        elif name == 'whistle':
            pulse = t if t < .22 else t - .29
            envelope = max(0, min(1, pulse / .019, (.22 - pulse) / .055))
            phase = tau * 1980 * t + .9 * sin(tau * 24 * t)
            sample = envelope * (.47 * sin(phase) + .11 * sin(2 * phase))
        else:  # golpe seco del balón
            envelope = min(1, t / .002) * exp(-29 * t)
            sample = envelope * (.55 * sin(2 * pi * (145 * t - 85 * t * t))
                                 + .34 * white * exp(-22 * t))
        pcm.append(int(32767 * max(-1, min(1, sample))))
    if sys.byteorder == 'big':
        pcm.byteswap()
    wav = BytesIO()
    with wave.open(wav, 'wb') as stream:
        stream.setparams((1, 2, SAMPLE_RATE, 0, 'NONE', 'not compressed'))
        stream.writeframes(pcm.tobytes())
    return wav.getvalue()


class AudioManager:
    def __init__(self):
        self.sounds = {}
        self.volume = 1.0
        self.paused = True
        self.rotor_running = False
        self.rotor_level = 0.0
        self.score = (0, 0)
        self.period = 1
        self.finished = False
        vfs = VirtualFileSystem.getGlobalPtr()
        folder = '/drone-football-audio'
        if not vfs.mount(VirtualFileMountRamdisk(), Filename(folder), 0):
            print('No se pudo preparar el audio en memoria.')
            return
        for name, duration in (('crowd', 4), ('rotor', 1), ('whistle', .54), ('kick', .18)):
            try:
                path = Filename(f'{folder}/{name}.wav')
                if not vfs.writeFile(path, _synthesize(name, duration), False):
                    raise OSError('no se pudo guardar el WAV en memoria')
                sound = application.base.loader.loadSfx(path)
                if sound is not None and sound.length() > 0:
                    sound.setLoop(name in ('crowd', 'rotor'))
                    self.sounds[name] = sound
            except (OSError, RuntimeError) as error:
                print(f'Audio {name} no disponible: {error}')
        self._apply_volume()

    def _apply_volume(self):
        for name, level in (('crowd', .36), ('rotor', self.rotor_level),
                            ('whistle', .62), ('kick', .55)):
            if name in self.sounds:
                self.sounds[name].setVolume(self.volume * level)

    def set_volume(self, volume):
        self.volume = max(0.0, min(1.0, volume))
        self._apply_volume()

    def set_paused(self, paused):
        if self.paused == paused:
            return
        self.paused = paused
        if paused:
            for sound in self.sounds.values():
                sound.stop()
            self.rotor_running = False
            self.rotor_level = 0.0
            self._apply_volume()
        elif 'crowd' in self.sounds:
            self.sounds['crowd'].play()

    def _play_once(self, name):
        if not self.paused and name in self.sounds:
            self.sounds[name].stop()
            self.sounds[name].play()

    def start_match(self):
        self.score = (0, 0)
        self.period = 1
        self.finished = False
        self._play_once('whistle')

    def play_kick(self):
        self._play_once('kick')

    def update(self, dt, telemetry, match_state):
        if self.paused:
            return

        score = (match_state['score_red'], match_state['score_blue'])
        # Silbato en gol, al pasar al segundo tiempo y al terminar el partido.
        period = match_state.get('period', self.period)
        finished = match_state.get('phase') == 'finished'
        if (score[0] > self.score[0] or score[1] > self.score[1]
                or period > self.period or (finished and not self.finished)):
            self._play_once('whistle')
        self.score = score
        self.period = period
        self.finished = finished

        rotor = self.sounds.get('rotor')
        if rotor is None:
            return
        flying = telemetry['mode'] != 'En tierra'
        if flying != self.rotor_running:
            self.rotor_running = flying
            if flying:
                rotor.play()
            else:
                rotor.stop()
                self.rotor_level = 0.0
        if flying:
            load = min(1, telemetry['speed'] / 30)
            target = .21 + .24 * load
            self.rotor_level += (target - self.rotor_level) * (1 - exp(-8 * dt))
            rotor.setPlayRate(.87 + .48 * load)
        rotor.setVolume(self.volume * self.rotor_level)

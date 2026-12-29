"""Vérification du clavier par une application UEFI, sans média Windows."""
import signal

import test_hv_xhci as usb
from mu_boot import require
from mu_keyboard import Keyboard


class ProbeKeyboard(Keyboard):
    def poll(self):
        if not self.device.delivered:
            self.device.queue(0x19)
        super().poll()


class Shell(usb.Shell):
    controller = ProbeKeyboard

    def line(self, level):
        if level:
            dev = self.device.device
            require(dev.descriptors == {1, 2, 33, 34} and dev.config and not dev.protocol,
                    'énumération HID incomplète')
            require(dev.delivered == [0x19, 0], 'appui ou relâchement absent')
            print('Mu, clavier HID détecté, descripteurs lus, touche V puis relâchement', flush=True)
        super().line(level)


if __name__ == '__main__':
    signal.alarm(75)
    usb.main(stage2=usb.Stage, probe_args=('--xhci-hid',), startup=usb.g.t.COMMANDS,
             shared=usb.g.t.Shared(), console_factory=lambda stage, ref, image: Shell(stage, 'normal'))
    signal.alarm(0)

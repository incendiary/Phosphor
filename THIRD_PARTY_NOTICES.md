# Third-party notices

Phosphor is licensed under the GNU General Public License, version 3 only
(see `LICENSE`). It includes, or builds on, the work listed here.

## MFscreen (Soldier of Fortran)

Phosphor is derived from work by Phil Young, Soldier of Fortran
(@mainframed767), marked "Copyright GPL 2012".
Source: https://github.com/mainframed/MFscreen

Modified by Adam H, 2019 to 2026: split into modules, extended with further
scan modes, and ported to Python 3.

## suite3270-full.patch (SensePost BIRP)

`suite3270-full.patch` comes from Big Iron Recon & Pwnage (BIRP) by SensePost
(Dominic White, @singe): https://github.com/sensepost/birp

The file is included unmodified. Upstream notice:

> Big Iron Recon & Pwnage by SensePost is licensed under a Creative Commons
> Attribution-ShareAlike 4.0 International License
> (http://creativecommons.org/licenses/by-sa/4.0/)
> Permissions beyond the scope of this license may be available at
> http://sensepost.com/contact us/.

CC BY-SA 4.0 lists GPL version 3 as a compatible licence for adaptations. As
part of this work the patch is distributed under GPL-3.0.

## suite3270

The Docker image contains `s3270`, built from suite3270 3.6ga4 by Paul Mattes
and others (https://x3270.miraheze.org/) with the patch above applied. suite3270
has its own BSD-style licence. The image carries the notice from the source it
was built from in `/app/licenses/suite3270.txt`.

## py3270

`py3270/__init__.py` is a copy of py3270 0.1.4
(https://pypi.org/project/py3270/, source at https://github.com/py3270/py3270),
with changes. Its author, Randy Syring, declared a BSD licence for that version.
The project later added this full text:

```
Copyright (c) 2018, Randy Syring and contributors
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:
    * Redistributions of source code must retain the above copyright
      notice, this list of conditions and the following disclaimer.
    * Redistributions in binary form must reproduce the above copyright
      notice, this list of conditions and the following disclaimer in the
      documentation and/or other materials provided with the distribution.
    * Neither the name of the <organization> nor the
      names of its contributors may be used to endorse or promote products
      derived from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND
ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL <COPYRIGHT HOLDER> BE LIABLE FOR ANY
DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES
(INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND
ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

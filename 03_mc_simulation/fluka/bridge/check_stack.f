*     Deterministic stack-hook regression, linked without transport kernel.
      PROGRAM CHECKSTACK
      INCLUDE 'dblprc.inc'
      INCLUDE 'dimpar.inc'
      INCLUDE 'evtflg.inc'
      INCLUDE 'trackr.inc'
      INCLUDE 'emfstk.inc'
      INCLUDE 'flkstk.inc'
      INTEGER NBIRTH, BEFORE
      COMMON /TESTBIRTH/ NBIRTH
      NBIRTH = 0
      NTRCKS = 10
      ISPUSR(MKBMX2) = 7
      ISPUSR(1) = 2
      LPAIRP = .FALSE.
      LPHOEL = .FALSE.
      LANNFL = .FALSE.
      LANNRS = .FALSE.
      LBRMSP = .FALSE.
      LDLTRY = .FALSE.
      LCMPTN = .TRUE.
      NPSTRT = 1
      NPEMF = 2
      ICHEMF(1) = 0
      ICHEMF(2) = -1
      CALL STUPRE
      IF ( IESPAK(MKBMX2,1) .NE. 7 ) STOP 1
      IF ( IESPAK(1,1) .NE. 2 ) STOP 2
      IF ( IESPAK(MKBMX2,2) .NE. 11 ) STOP 3
      IF ( IESPAK(1,2) .NE. 7 ) STOP 4
      IF ( NBIRTH .NE. 1 ) STOP 5
*     Bremsstrahlung: charged continuation and new photon.
      LCMPTN = .FALSE.
      LBRMSP = .TRUE.
      ICHEMF(1) = -1
      ICHEMF(2) = 0
      CALL STUPRE
      IF ( IESPAK(MKBMX2,1) .NE. 7 ) STOP 6
      IF ( IESPAK(1,1) .NE. 2 ) STOP 7
      IF ( IESPAK(MKBMX2,2) .NE. 12 ) STOP 8
      IF ( IESPAK(1,2) .NE. 7 ) STOP 9
*     FLKSTK continuation then daughter, preserving native allocation.
      NPFLKA = 1
      CALL STUPRF ( 1, 1, ZERZER, ZERZER, ZERZER, 1, 1 )
      IF ( ISPARK(MKBMX2,1) .NE. 7 ) STOP 10
      IF ( ISPARK(1,1) .NE. 2 ) STOP 11
      CALL STUPRF ( 1, 1, ZERZER, ZERZER, ZERZER, 2, 1 )
      IF ( ISPARK(MKBMX2,1) .NE. 13 ) STOP 12
      IF ( ISPARK(1,1) .NE. 7 ) STOP 13
      IF ( NBIRTH .NE. 3 ) STOP 14
*     Pair, photoelectric and annihilation create all new identities.
      LBRMSP = .FALSE.
      DO I = 1, 4
         LPAIRP = I .EQ. 1
         LPHOEL = I .EQ. 2
         LANNFL = I .EQ. 3
         LANNRS = I .EQ. 4
         BEFORE = NTRCKS
         CALL STUPRE
         IF ( IESPAK(MKBMX2,1) .NE. BEFORE+1 ) STOP 16
         IF ( IESPAK(MKBMX2,2) .NE. BEFORE+2 ) STOP 17
         IF ( IESPAK(1,1) .NE. 7 ) STOP 18
         IF ( IESPAK(1,2) .NE. 7 ) STOP 19
      END DO
*     Rayleigh/no creation flag: inherited identity and parent survive.
      LANNRS = .FALSE.
      BEFORE = NTRCKS
      CALL STUPRE
      IF ( NTRCKS .NE. BEFORE ) STOP 20
      IF ( IESPAK(MKBMX2,1) .NE. 7 ) STOP 21
      IF ( IESPAK(1,1) .NE. 2 ) STOP 22
*     Moller: last particle is new. Bhabha: negative charge is new.
      LDLTRY = .TRUE.
      ICHEMF(1) = -1
      ICHEMF(2) = -1
      CALL STUPRE
      IF ( IESPAK(MKBMX2,1) .NE. 7 ) STOP 23
      IF ( IESPAK(1,1) .NE. 2 ) STOP 24
      IF ( IESPAK(MKBMX2,2) .NE. 22 ) STOP 25
      IF ( IESPAK(1,2) .NE. 7 ) STOP 26
      ICHEMF(2) = 1
      CALL STUPRE
      IF ( IESPAK(MKBMX2,1) .NE. 23 ) STOP 27
      IF ( IESPAK(1,1) .NE. 7 ) STOP 28
      IF ( IESPAK(MKBMX2,2) .NE. 7 ) STOP 29
      IF ( IESPAK(1,2) .NE. 2 ) STOP 30
      IF ( NBIRTH .NE. 13 ) STOP 31
      WRITE (*,*) 'Native stack continuation and direct parent passed'
      END
      SUBROUTINE GRAALBIRTH (TRACK, PARENT, PARTICLE, KIND,
     &                       PROCESS, AVAILABLE, X, Y, Z, TIME)
      INTEGER TRACK, PARENT, PARTICLE, KIND, PROCESS, AVAILABLE
      DOUBLE PRECISION X, Y, Z, TIME
      INTEGER NBIRTH
      COMMON /TESTBIRTH/ NBIRTH
      IF ( PARENT .NE. 7 .OR. TRACK .LE. PARENT ) STOP 15
      NBIRTH = NBIRTH + 1
      END

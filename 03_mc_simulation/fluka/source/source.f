*     One FLUKA history per origin. Lengths cm, momenta GeV/c, age s.
      SUBROUTINE SOURCE ( NOMORE )
      INCLUDE 'dblprc.inc'
      INCLUDE 'dimpar.inc'
      INCLUDE 'iounit.inc'
      INCLUDE 'evtflg.inc'
      INCLUDE 'flkstk.inc'
      INCLUDE 'paprop.inc'
      INCLUDE 'sourcm.inc'
      INCLUDE 'sumcou.inc'
      INTEGER NOMORE, NPART, I, ID, IOS, IDISC, MLATTC, ISPR
      INTEGER, PARAMETER :: INUNIT = 97
      INTEGER*8 GRAAL_ORIGIN
      COMMON /GRSRC/ GRAAL_ORIGIN
      DOUBLE PRECISION X, Y, Z, PX, PY, PZ, P, MASS
      LOGICAL LFIRST
      SAVE LFIRST
      DATA LFIRST / .TRUE. /

      NOMORE = 0
      IF ( LFIRST ) THEN
         LFIRST = .FALSE.
         LUSSRC = .TRUE.
         TKESUM = ZERZER
         CALL OAUXFI ( 'graal_primaries.dat', INUNIT, 'OLD', IOS )
         IF ( IOS .NE. 0 ) CALL FLABRT ( 'SOURCE', 'Open primaries' )
      END IF
      READ ( INUNIT, *, IOSTAT=IOS ) GRAAL_ORIGIN, NPART, X, Y, Z
      IF ( IS_IOSTAT_END(IOS) ) THEN
         NOMORE = 1
         RETURN
      END IF
      IF ( IOS .NE. 0 .OR. NPART .LT. 1 .OR. NPART .GT. 9 .OR.
     &     GRAAL_ORIGIN .LT. 0 .OR. NPFLKA .NE. 0 )
     &   CALL FLABRT ( 'SOURCE', 'Invalid origin or stack' )
      DO I = 1, NPART
         READ ( INUNIT, *, IOSTAT=IOS ) ID, PX, PY, PZ
         IF ( IOS .NE. 0 .OR. ( ID .NE. 1 .AND. ID .NE. 7 ) )
     &      CALL FLABRT ( 'SOURCE', 'Invalid primary record' )
         P = SQRT ( PX*PX + PY*PY + PZ*PZ )
         IF ( P .EQ. ZERZER .AND. ID .EQ. 7 )
     &      CALL FLABRT ( 'SOURCE', 'Zero photon momentum' )
         MASS = AM(ID)
         NPFLKA = I
         WTFLK(I) = ONEONE
         WEIPRI = WEIPRI + ONEONE
         ILOFLK(I) = ID
         LRADDC(I) = .FALSE.
         IGROUP(I) = 0
         IRDAZM(I) = 0
         LFRPHN(I) = .FALSE.
         PMOFLK(I) = P
         TKEFLK(I) = P*P / ( SQRT(P*P + MASS*MASS) + MASS )
         TXFLK(I) = ZERZER
         TYFLK(I) = ZERZER
         TZFLK(I) = ONEONE
         IF ( P .GT. ZERZER ) THEN
            TXFLK(I) = PX / P
            TYFLK(I) = PY / P
            TZFLK(I) = PZ / P
         END IF
         XFLK(I) = X
         YFLK(I) = Y
         ZFLK(I) = Z
         LOFLK(I) = 1
         LOUSE(I) = 0
         KCHFLK(I) = 0
         ECRFLK(I) = ZERZER
         INFSTK(I) = 0
         LNFSTK(I) = 0
         ANFSTK(I) = ZERZER
         IPRSTK(I) = 0
         EKPSTK(I) = ZERZER
         DO ISPR = 1, MKBMX1
            SPAREK(ISPR,I) = ZERZER
         END DO
         DO ISPR = 1, MKBMX2
            ISPARK(ISPR,I) = 0
         END DO
*        Integer user slot 1 is direct parent; primaries have parent 0.
         ISPARK(1,I) = 0
         ISPARK(MKBMX2,I) = I
         NPARMA = NPARMA + 1
         NUMPAR(I) = NPARMA
         NEVENT(I) = 0
         DFNEAR(I) = ZERZER
         AKNSHR(I) = -TWOTWO
         AGESTK(I) = ZERZER
         TXPOL(I) = -TWOTWO
         TYPOL(I) = ZERZER
         TZPOL(I) = ZERZER
         RADDLY(I) = ZERZER
         TKESUM = TKESUM + TKEFLK(I) + AMDISC(ID)
         CALL GEOCRS ( TXFLK(I), TYFLK(I), TZFLK(I) )
         CALL GEOREG ( X, Y, Z, NRGFLK(I), IDISC )
         IF ( IDISC .NE. 0 )
     &      CALL FLABRT ( 'SOURCE', 'Unlocated source vertex' )
         CALL GEOHSM ( NHSPNT(I), 1, -11, MLATTC )
         NLATTC(I) = MLATTC
         CMPATH(I) = ZERZER
      END DO
      NTRCKS = NPFLKA
      CALL SOEVSV
      RETURN
      END

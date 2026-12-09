      SUBROUTINE USRINI ( WHAT, SDUM )
      INCLUDE 'dblprc.inc'
      INCLUDE 'dimpar.inc'
      INCLUDE 'iounit.inc'
      DOUBLE PRECISION WHAT(6), X, Y, Z
      CHARACTER*8 SDUM, NAME
      INTEGER IOS, I, REGION, IDISC
      CALL OAUXFI ('probes.dat',98,'OLD',IOS)
      IF ( IOS .NE. 0 ) CALL FLABRT ('USRINI','Open probes')
      OPEN ( UNIT=99, FILE='probes.outs', STATUS='NEW', IOSTAT=IOS )
      IF ( IOS .NE. 0 ) CALL FLABRT ('USRINI','Write probes')
      DO
         READ ( 98, *, IOSTAT=IOS ) I, X, Y, Z
         IF ( IS_IOSTAT_END(IOS) ) EXIT
         IF ( IOS .NE. 0 ) CALL FLABRT ('USRINI','Read probe')
         CALL GEOCRS (0.2672612419124244D0,0.5345224838248488D0,
     &                0.8017837257372732D0)
         CALL GEOREG ( X, Y, Z, REGION, IDISC )
         CALL GEOR2N ( REGION, NAME, IOS )
         WRITE ( 99, * ) I, REGION, ' ', NAME, IDISC, IOS
      END DO
      CLOSE ( 98 )
      CLOSE ( 99 )
      END

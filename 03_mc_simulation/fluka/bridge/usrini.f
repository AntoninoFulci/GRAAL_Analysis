      SUBROUTINE USRINI ( WHAT, SDUM )
      INCLUDE 'dblprc.inc'
      INCLUDE 'dimpar.inc'
      INCLUDE 'iounit.inc'
      DIMENSION WHAT(6)
      CHARACTER*8 SDUM
      LUSRIN = .TRUE.
      CALL MYUSRINI
      CALL GRAALOPEN
      RETURN
      END
